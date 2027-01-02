-- Owner-only upgrade after the editing migration; existing receipts stay immutable.
BEGIN;
ALTER TABLE agent_action DROP CONSTRAINT agent_action_kind_check;
ALTER TABLE agent_action ADD CONSTRAINT agent_action_kind_check CHECK(kind IN ('source.write','kernel.execute'));
CREATE OR REPLACE FUNCTION agent_action_prepare(h TEXT,digest TEXT,rid TEXT,kind TEXT,raw BYTEA) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g JSONB; d JSONB; x public.agent_action; policy public.publication_policy;
 dg TEXT; login TEXT; principal TEXT; pub TEXT:=replace(gen_random_uuid()::text,'-','');
 now_at TIMESTAMPTZ:=clock_timestamp(); source_pub TEXT;
BEGIN
 g:=public.agent_current(h,digest,kind);
 IF g IS NULL THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.agent_grant WHERE id=g->>'id' FOR UPDATE;
 IF public.agent_current(h,digest,kind) IS NULL
 THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 IF rid IS NULL OR rid!~'^[0-9a-f]{32}$' OR kind NOT IN ('source.write','kernel.execute')
 OR raw IS NULL OR octet_length(raw) NOT BETWEEN 1 AND 128000
 THEN RAISE EXCEPTION 'invalid agent proposal' USING ERRCODE='22023'; END IF;
 d:=convert_from(raw,'UTF8')::jsonb;dg:=encode(sha256(raw),'hex');
 IF d->>'id' IS DISTINCT FROM rid OR d->>'grant' IS DISTINCT FROM g->>'id'
 OR d->>'human' IS DISTINCT FROM g->'binding'->>'human'
 OR d->>'hub' IS DISTINCT FROM h OR d->>'project' IS DISTINCT FROM g->'binding'->>'project'
 OR d->>'binding_version' IS DISTINCT FROM g->'binding'->>'version'
 OR d->'data'->>'kind' IS DISTINCT FROM kind
 THEN RAISE EXCEPTION 'agent proposal context changed' USING ERRCODE='40001'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('agent_action/'||rid,0));
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 IF FOUND THEN
  IF x.grant_id<>g->>'id' OR x.request_sha256<>dg OR x.kind<>kind
  THEN RAISE EXCEPTION 'agent proposal conflict' USING ERRCODE='40001'; END IF;
  IF NOT EXISTS(SELECT 1 FROM public.publication_record WHERE id=x.publication_id
  AND payload IS NOT NULL AND (expires_at IS NULL OR expires_at>clock_timestamp()))
  THEN RAISE EXCEPTION 'agent proposal expired' USING ERRCODE='P0002'; END IF;
  RETURN public.agent_action_receipt(rid);
 END IF;
 IF (SELECT count(*) FROM public.agent_action WHERE grant_id=g->>'id')>=16
 THEN RAISE EXCEPTION 'agent proposal count bound' USING ERRCODE='54000'; END IF;
 SELECT * INTO policy FROM public.publication_policy WHERE id=g->'policy'->>'retention_policy'
 AND environment=g->'binding'->>'environment' AND project=g->'binding'->>'project'
 AND lifecycle='active' FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'agent proposal retention unavailable' USING ERRCODE='P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(
 'publication_retention/'||policy.environment||'/'||policy.project,0));
 IF coalesce((SELECT sum(octet_length(payload)) FROM public.publication_record
 WHERE publication_record.environment=policy.environment AND publication_record.project=policy.project AND publication_record.kind='agent'),0)+octet_length(raw)
 >(g->'policy'->>'max_retained_bytes')::bigint
 THEN RAISE EXCEPTION 'agent retained proposal bound' USING ERRCODE='54000'; END IF;
 SELECT research_login,binding->'analysis'->>'principal' INTO login,principal
 FROM public.workspace_user WHERE hub=h AND username=g->'binding'->>'human';
 INSERT INTO public.publication_record VALUES(pub,policy.environment,policy.project,login,principal,
 'agent',policy.id,policy.lifecycle,dg,raw,jsonb_build_object('agent_action',rid,'kind',kind),
 '[]',NULL,now_at,now_at+policy.minimum_seconds*interval '1 second',
 CASE WHEN policy.expiry_seconds IS NULL THEN NULL ELSE now_at+policy.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.publication_hold VALUES(pub,'agent_pending_'||rid,session_user,now_at,NULL,NULL);
 SELECT publication_id INTO source_pub FROM public.workspace_checkpoint
 WHERE hub=h AND username=g->'binding'->>'human' AND id=g->'binding'->'checkpoint'->>'id';
 INSERT INTO public.publication_reference VALUES(pub,source_pub);
 INSERT INTO public.agent_action(id,grant_id,publication_id,kind,request_sha256)
 VALUES(rid,g->>'id',pub,kind,dg);
 INSERT INTO public.agent_event(id,hub,project,human,grant_id,kind,version)
 VALUES(replace(gen_random_uuid()::text,'-',''),h,policy.project,g->'binding'->>'human',g->>'id',
 'proposal',dg);
 RETURN public.agent_action_receipt(rid);
END $$;
CREATE OR REPLACE FUNCTION agent_action_begin(h TEXT,digest TEXT,rid TEXT) RETURNS TABLE(receipt JSONB,payload BYTEA,started BOOLEAN)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE x public.agent_action; g JSONB; raw BYTEA; ag public.agent_grant;
BEGIN
 ag:=public.agent_source_lock(h,rid);
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 g:=public.agent_current(h,digest,x.kind);
 IF g IS NULL OR g->>'id'<>x.grant_id OR ag.token_sha256<>digest
 THEN RAISE EXCEPTION 'agent action unavailable' USING ERRCODE='P0002'; END IF;
 IF x.state IN ('running','complete','failed','uncertain') THEN
  RETURN QUERY SELECT public.agent_action_receipt(rid),NULL::bytea,FALSE; RETURN;
 END IF;
 IF x.state<>'approved' OR x.approved_by IS DISTINCT FROM g->'binding'->>'human'
 THEN RAISE EXCEPTION 'human approval required' USING ERRCODE='42501'; END IF;
 IF EXISTS(SELECT 1 FROM public.agent_action ax JOIN public.agent_grant gx ON gx.id=ax.grant_id
 WHERE gx.hub=h AND gx.human=ag.human AND ax.id<>rid AND (ax.kind='source.write' OR x.kind='kernel.execute')
 AND ax.state IN ('running','uncertain'))
 THEN RAISE EXCEPTION 'source reconciliation required' USING ERRCODE='40001'; END IF;
 SELECT pr.payload INTO raw FROM public.publication_record pr WHERE pr.id=x.publication_id
 AND pr.payload IS NOT NULL AND pr.sha256=x.request_sha256
 AND encode(sha256(pr.payload),'hex')=x.request_sha256
 AND (pr.expires_at IS NULL OR pr.expires_at>clock_timestamp());
 IF NOT FOUND THEN RAISE EXCEPTION 'agent action expired' USING ERRCODE='P0002'; END IF;
 UPDATE public.agent_action SET state='running' WHERE id=rid;
 RETURN QUERY SELECT public.agent_action_receipt(rid),raw,TRUE;
END $$;
CREATE OR REPLACE FUNCTION agent_result(h TEXT,rid TEXT,status TEXT,details JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE x public.agent_action; g public.agent_grant; cp public.workspace_checkpoint; d JSONB; pr public.publication_record;
BEGIN
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 SELECT * INTO g FROM public.agent_grant WHERE id=x.grant_id AND hub=h;
 IF NOT FOUND OR status NOT IN ('complete','failed','uncertain') OR details IS NULL
 OR jsonb_typeof(details)<>'object' OR octet_length(details::text)>4000
 THEN RAISE EXCEPTION 'agent result unavailable' USING ERRCODE='22023'; END IF;
 IF details ? 'checkpoint_id' THEN
  SELECT * INTO cp FROM public.workspace_checkpoint WHERE id=details->>'checkpoint_id'
  AND hub=h AND username=g.human AND session_id=g.binding->>'session';
  SELECT * INTO pr FROM public.publication_record WHERE id=cp.publication_id AND payload IS NOT NULL
  AND sha256=details->>'checkpoint_sha256' AND sha256=cp.sha256
  AND encode(sha256(payload),'hex')=sha256;
  IF NOT FOUND THEN RAISE EXCEPTION 'agent checkpoint receipt unavailable' USING ERRCODE='40001'; END IF;
  SELECT convert_from(payload,'UTF8')::jsonb->'data' INTO d FROM public.publication_record WHERE id=x.publication_id;
  IF convert_from(pr.payload,'UTF8')::jsonb->'files'->(d->>'path')->>'sha256'
   IS DISTINCT FROM details->>'file_sha256'
  THEN RAISE EXCEPTION 'agent checkpoint source mismatch' USING ERRCODE='40001'; END IF;
  INSERT INTO public.publication_reference VALUES(x.publication_id,cp.publication_id) ON CONFLICT DO NOTHING;
  IF status='complete' AND details->>'file_sha256' IS DISTINCT FROM
   encode(sha256(convert_to(d->>'content','UTF8')),'hex')
  THEN RAISE EXCEPTION 'approved source result mismatch' USING ERRCODE='40001'; END IF;
 ELSIF status='complete' AND x.kind='source.write' THEN
  RAISE EXCEPTION 'complete source edit requires retained checkpoint' USING ERRCODE='40001';
 END IF;
 IF x.kind='kernel.execute' AND status='complete' THEN
  SELECT convert_from(payload,'UTF8')::jsonb->'data' INTO d FROM public.publication_record WHERE id=x.publication_id;
  IF details->>'kernel' IS DISTINCT FROM d->>'kernel' OR details->>'execution_id' IS NULL
  OR details->>'output_sha256' IS NULL OR details->>'output_sha256' !~ '^[0-9a-f]{64}$'
  THEN RAISE EXCEPTION 'kernel receipt integrity unavailable' USING ERRCODE='40001'; END IF;
 END IF;
 UPDATE public.agent_action SET state=status,result=details WHERE id=rid;
 IF status IN ('complete','failed') THEN
  UPDATE public.publication_hold SET released_by=session_user,released_at=clock_timestamp()
  WHERE record_id=x.publication_id AND ticket='agent_pending_'||rid AND released_at IS NULL;
 END IF;
 INSERT INTO public.agent_event(id,hub,project,human,grant_id,kind,version)
 VALUES(replace(gen_random_uuid()::text,'-',''),h,g.project,g.human,g.id,status,x.request_sha256);
 RETURN public.agent_action_receipt(rid);
END $$;

CREATE FUNCTION agent_kernel_resolve(h TEXT,a TEXT,p TEXT,rid TEXT,dg TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; x public.agent_action;
BEGIN
 g:=public.agent_source_lock(h,rid);
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 IF g.human<>a OR g.project<>p OR x.request_sha256<>dg OR x.kind<>'kernel.execute'
 OR x.state NOT IN ('running','uncertain') OR NOT public.team_project_allowed(h,a,p)
 OR NOT EXISTS(SELECT 1 FROM public.workspace_session WHERE id=g.binding->>'session'
 AND username=a AND hub=h AND status IN ('stopped','revoked','failed','ttl','idle'))
 THEN RAISE EXCEPTION 'dedicated workspace must be stopped before kernel reconciliation' USING ERRCODE='40001'; END IF;
 RETURN public.agent_result(h,rid,'failed','{"code":"stopped_workspace_execution_unconfirmed"}'::jsonb);
END $$;
REVOKE ALL ON FUNCTION agent_kernel_resolve(text,text,text,text,text) FROM PUBLIC;
COMMIT;
