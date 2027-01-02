-- Installed with schema.sql, before granting runtime functions.
BEGIN;
-- Existing inspection installations used 8 KB, below an actual full profile.
-- Preserve token validation while keeping the upgraded metadata explicitly bounded.
ALTER TABLE agent_grant DROP CONSTRAINT agent_grant_check;
ALTER TABLE agent_grant ADD CONSTRAINT agent_grant_check
 CHECK(token_sha256~'^[0-9a-f]{64}$' AND octet_length(binding::text)<=64000);
ALTER TABLE publication_record DROP CONSTRAINT publication_record_kind_check;
ALTER TABLE publication_record ADD CONSTRAINT publication_record_kind_check
 CHECK(kind IN ('cache','draft','report','scratch','run','study','agent'));
CREATE TABLE agent_action (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),grant_id TEXT NOT NULL REFERENCES agent_grant(id),
 publication_id TEXT NOT NULL UNIQUE REFERENCES publication_record(id),kind TEXT NOT NULL
 CHECK(kind IN ('source.write')),
 request_sha256 TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'proposed'
 CHECK(state IN ('proposed','approved','running','complete','failed','uncertain')),
 approved_by TEXT,approved_at TIMESTAMPTZ,result JSONB NOT NULL DEFAULT '{}'::jsonb,
 CHECK(octet_length(result::text)<=4000),created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
REVOKE ALL ON agent_action FROM PUBLIC;
ALTER TABLE agent_action ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_action FORCE ROW LEVEL SECURITY;
DO $$ BEGIN EXECUTE format(
 'CREATE POLICY owner_maintenance ON agent_action TO %I USING(true) WITH CHECK(true)',current_user);
END $$;

CREATE FUNCTION agent_action_receipt(rid TEXT) RETURNS JSONB
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT jsonb_build_object('schema_version',1,'id',a.id,'grant',a.grant_id,'kind',a.kind,
 'request_sha256',a.request_sha256,'state',a.state,'approved_by',a.approved_by,'result',a.result)
 FROM public.agent_action a WHERE a.id=rid
$$;
-- agent_action_receipt is deliberately NOT granted to any runtime login.

CREATE FUNCTION agent_action_prepare(h TEXT,digest TEXT,rid TEXT,kind TEXT,raw BYTEA) RETURNS JSONB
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
 IF rid IS NULL OR rid!~'^[0-9a-f]{32}$' OR kind NOT IN ('source.write')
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

CREATE FUNCTION agent_action_human(h TEXT,a TEXT,p TEXT,rid TEXT)
RETURNS TABLE(receipt JSONB,payload BYTEA,policy JSONB,policy_sha256 TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.agent_action_receipt(x.id),CASE WHEN pr.expires_at IS NULL OR pr.expires_at>clock_timestamp()
 THEN pr.payload ELSE NULL END,q.body,q.sha256 FROM public.agent_action x
 JOIN public.agent_grant g ON g.id=x.grant_id JOIN public.publication_record pr ON pr.id=x.publication_id
 JOIN public.agent_policy q ON q.hub=g.hub AND q.project=g.project AND q.id=g.policy_id
 WHERE x.id=rid AND g.hub=h AND g.human=a AND g.project=p AND q.sha256=g.policy_sha256
 AND public.team_project_allowed(h,a,p)
$$;

CREATE FUNCTION agent_action_approve(h TEXT,a TEXT,p TEXT,rid TEXT,dg TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE x public.agent_action; g public.agent_grant;
BEGIN
 IF NOT public.team_project_allowed(h,a,p)
 THEN RAISE EXCEPTION 'agent approval unavailable' USING ERRCODE='P0002'; END IF;
 SELECT * INTO x FROM public.agent_action WHERE id=rid FOR UPDATE;
 SELECT * INTO g FROM public.agent_grant WHERE id=x.grant_id AND hub=h AND human=a AND project=p;
 IF NOT FOUND OR public.agent_current(h,g.token_sha256,x.kind) IS NULL
 OR x.request_sha256 IS DISTINCT FROM dg OR x.state NOT IN ('proposed','approved')
 OR NOT EXISTS(SELECT 1 FROM public.publication_record WHERE id=x.publication_id
 AND payload IS NOT NULL AND (expires_at IS NULL OR expires_at>clock_timestamp()))
 THEN RAISE EXCEPTION 'agent approval unavailable or changed' USING ERRCODE='40001'; END IF;
 UPDATE public.agent_action SET state='approved',approved_by=a,approved_at=clock_timestamp() WHERE id=rid;
 INSERT INTO public.agent_event(id,hub,project,human,grant_id,kind,version)
 VALUES(replace(gen_random_uuid()::text,'-',''),h,p,a,g.id,'approve',dg);
 RETURN public.agent_action_receipt(rid);
END $$;

-- One lock order for claim, effects, rejection and human recovery. No runtime
-- caller receives this helper; external functions validate their own actor.
CREATE FUNCTION agent_source_lock(h TEXT,rid TEXT) RETURNS public.agent_grant
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; c public.workspace_controller;
BEGIN
 IF NOT public.workspace_controlled(h) THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 SELECT ag.* INTO g FROM public.agent_action ax JOIN public.agent_grant ag ON ag.id=ax.grant_id
 WHERE ax.id=rid AND ag.hub=h;
 IF NOT FOUND THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 SELECT * INTO c FROM public.workspace_controller WHERE hub=h;
 PERFORM pg_advisory_xact_lock(hashtextextended('workspace/'||c.environment||'/'||c.project,0));
 PERFORM 1 FROM public.agent_action WHERE id=rid FOR UPDATE;
 RETURN g;
END $$;

CREATE FUNCTION agent_action_begin(h TEXT,digest TEXT,rid TEXT) RETURNS TABLE(receipt JSONB,payload BYTEA,started BOOLEAN)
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
 WHERE gx.hub=h AND gx.human=ag.human AND ax.id<>rid AND ax.kind='source.write'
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

CREATE FUNCTION agent_action_inspect(h TEXT,digest TEXT,rid TEXT) RETURNS JSONB
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.agent_action_receipt(x.id) FROM public.agent_action x
 JOIN public.agent_grant g ON g.id=x.grant_id
 WHERE x.id=rid AND g.hub=h AND g.token_sha256=digest
 AND public.agent_current(h,digest,x.kind) IS NOT NULL
$$;

CREATE FUNCTION agent_result(h TEXT,rid TEXT,status TEXT,details JSONB) RETURNS JSONB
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
 ELSIF status='complete' THEN
  RAISE EXCEPTION 'complete source edit requires retained checkpoint' USING ERRCODE='40001';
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

CREATE FUNCTION agent_action_finish(h TEXT,digest TEXT,rid TEXT,status TEXT,result JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE x public.agent_action; g public.agent_grant;
BEGIN
 g:=public.agent_source_lock(h,rid);
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 IF g.token_sha256<>digest OR x.approved_by IS DISTINCT FROM g.human
 THEN RAISE EXCEPTION 'agent result unavailable' USING ERRCODE='P0002'; END IF;
 IF x.state=status AND x.result=result THEN RETURN public.agent_action_receipt(rid); END IF;
 IF x.state<>'running' THEN RAISE EXCEPTION 'agent result changed' USING ERRCODE='40001'; END IF;
 RETURN public.agent_result(h,rid,status,result);
END $$;

CREATE FUNCTION agent_authority_lock(h TEXT,rid TEXT) RETURNS public.agent_grant
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; u public.workspace_user;
BEGIN
 g:=public.agent_source_lock(h,rid);
 PERFORM 1 FROM public.workspace_controller WHERE hub=h FOR SHARE;
 PERFORM 1 FROM public.team_project WHERE hub=h AND id=g.project FOR SHARE;
 PERFORM 1 FROM public.team_project_grant WHERE hub=h AND project=g.project AND username=g.human FOR SHARE;
 SELECT * INTO u FROM public.workspace_user WHERE hub=h AND username=g.human FOR SHARE;
 PERFORM 1 FROM public.research_identity WHERE login=u.research_login FOR SHARE;
 PERFORM 1 FROM public.workspace_policy WHERE id=u.policy_id FOR SHARE;
 PERFORM 1 FROM public.agent_control WHERE hub=h AND project=g.project FOR SHARE;
 PERFORM 1 FROM public.agent_policy WHERE hub=h AND project=g.project AND id=g.policy_id FOR SHARE;
 PERFORM 1 FROM public.agent_grant WHERE id=g.id FOR SHARE;
 PERFORM 1 FROM public.workspace_session WHERE id=g.binding->>'session' AND hub=h AND username=g.human FOR UPDATE;
 PERFORM 1 FROM public.publication_policy WHERE id IN (
 SELECT wp.policy->>'retention_policy' FROM public.workspace_policy wp WHERE wp.id=u.policy_id
 UNION SELECT ap.body->>'retention_policy' FROM public.agent_policy ap WHERE ap.hub=h AND ap.project=g.project AND ap.id=g.policy_id
 ) FOR SHARE;
 IF NOT public.team_project_allowed(h,g.human,g.project) OR NOT EXISTS(
 SELECT 1 FROM public.workspace_session WHERE id=g.binding->>'session' AND status='stopped')
 THEN RAISE EXCEPTION 'owned stopped workspace unavailable' USING ERRCODE='P0002'; END IF;
 RETURN g;
END $$;

CREATE FUNCTION agent_edit_fence(h TEXT,digest TEXT,rid TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; current_grant JSONB;
BEGIN
 g:=public.agent_authority_lock(h,rid);
 IF g.token_sha256<>digest OR NOT EXISTS(SELECT 1 FROM public.agent_action
 WHERE id=rid AND state='running' AND approved_by=g.human)
 THEN RAISE EXCEPTION 'approved source effect unavailable' USING ERRCODE='P0002'; END IF;
 current_grant:=public.agent_current(h,digest,'source.write');
 IF current_grant IS NULL THEN RAISE EXCEPTION 'agent source binding changed' USING ERRCODE='40001'; END IF;
 RETURN current_grant;
END $$;

CREATE FUNCTION agent_recovery_fence(h TEXT,a TEXT,p TEXT,rid TEXT,dg TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; x public.agent_action;
BEGIN
 g:=public.agent_authority_lock(h,rid);
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 IF g.human<>a OR g.project<>p OR x.request_sha256<>dg OR x.state NOT IN ('running','uncertain')
 THEN RAISE EXCEPTION 'agent recovery unavailable or changed' USING ERRCODE='40001'; END IF;
 RETURN jsonb_build_object('binding',g.binding,'receipt',public.agent_action_receipt(rid),
 'payload',(SELECT encode(payload,'hex') FROM public.publication_record WHERE id=x.publication_id),
 'policy',(SELECT body FROM public.agent_policy WHERE hub=h AND project=p AND id=g.policy_id));
END $$;

CREATE FUNCTION agent_action_resolve(h TEXT,a TEXT,p TEXT,rid TEXT,dg TEXT,status TEXT,details JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 PERFORM public.agent_recovery_fence(h,a,p,rid,dg);
 IF status NOT IN ('complete','failed') OR NOT details ? 'checkpoint_id'
 THEN RAISE EXCEPTION 'invalid source reconciliation' USING ERRCODE='22023'; END IF;
 RETURN public.agent_result(h,rid,status,details);
END $$;

CREATE FUNCTION agent_action_reject(h TEXT,a TEXT,p TEXT,rid TEXT,dg TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; x public.agent_action;
BEGIN
 g:=public.agent_source_lock(h,rid);
 SELECT * INTO x FROM public.agent_action WHERE id=rid;
 IF g.human<>a OR g.project<>p OR NOT public.team_project_allowed(h,a,p)
 OR x.request_sha256<>dg OR x.state NOT IN ('proposed','approved')
 THEN RAISE EXCEPTION 'source rejection unavailable or changed' USING ERRCODE='40001'; END IF;
 RETURN public.agent_result(h,rid,'failed','{"code":"human_rejected"}'::jsonb);
END $$;

CREATE FUNCTION agent_workspace_quiescent(h TEXT,a TEXT) RETURNS BOOLEAN
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.workspace_controlled(h) AND NOT EXISTS(
 SELECT 1 FROM public.agent_action x JOIN public.agent_grant g ON g.id=x.grant_id
 WHERE g.hub=h AND g.human=a AND x.kind='source.write' AND x.state IN ('running','uncertain'))
$$;

-- Native admission remains fenced even when an older runtime lacks the Python
-- guard or a route is disabled. No new caller table privileges are required.
CREATE FUNCTION agent_session_admission() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NEW.status IN ('starting','running') AND EXISTS(
 SELECT 1 FROM public.agent_action x JOIN public.agent_grant g ON g.id=x.grant_id
 WHERE g.hub=NEW.hub AND g.human=NEW.username AND x.kind='source.write'
 AND x.state IN ('running','uncertain')) THEN
 RAISE EXCEPTION 'source reconciliation required' USING ERRCODE='40001'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER agent_session_admission BEFORE INSERT OR UPDATE OF status
 ON public.workspace_session FOR EACH ROW EXECUTE FUNCTION agent_session_admission();

DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND proname IN ('agent_action_receipt','agent_action_prepare','agent_action_human',
 'agent_action_approve','agent_action_begin','agent_action_finish','agent_action_inspect',
 'agent_workspace_quiescent','agent_source_lock','agent_result','agent_authority_lock',
 'agent_edit_fence','agent_recovery_fence','agent_action_resolve','agent_action_reject','agent_session_admission') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
