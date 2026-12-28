-- Owner-applied append-only migration. The controller is a trusted runtime
-- verifier; publishers and app SQL identities cannot attest candidate readiness.
BEGIN;
CREATE TABLE dashboard_candidate (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 app_id TEXT NOT NULL REFERENCES dashboard_app(id), actor TEXT NOT NULL,
 review_id TEXT NOT NULL REFERENCES dashboard_review(id),
 release_id TEXT NOT NULL REFERENCES dashboard_release(id),
 expected_version BIGINT NOT NULL CHECK(expected_version>=0),
 account TEXT NOT NULL REFERENCES workspace_user(username),
 authority_hash TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 deadline TIMESTAMPTZ NOT NULL, ready_until TIMESTAMPTZ,
 state TEXT NOT NULL DEFAULT 'checking' CHECK(state IN ('checking','ready','failed','committed')),
 cancel_requested BOOLEAN NOT NULL DEFAULT FALSE,
 attempt_id TEXT, metrics_sha256 TEXT, failure_code TEXT
);
CREATE UNIQUE INDEX dashboard_one_check ON dashboard_candidate(hub) WHERE state='checking';
REVOKE ALL ON dashboard_candidate FROM PUBLIC;
ALTER TABLE dashboard_candidate ENABLE ROW LEVEL SECURITY;
ALTER TABLE dashboard_candidate FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
 EXECUTE format('CREATE POLICY owner_maintenance ON dashboard_candidate TO %I USING(true) WITH CHECK(true)',current_user);
END $$;
CREATE POLICY broker ON dashboard_candidate FOR SELECT USING(workspace_controlled(hub));

CREATE FUNCTION dashboard_authority_hash(rid TEXT,review TEXT) RETURNS TEXT
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT encode(sha256(convert_to(jsonb_build_object(
  'release',to_jsonb(r),'app',to_jsonb(a),'review',to_jsonb(v),
  'controller',(SELECT to_jsonb(c) FROM public.workspace_controller c WHERE c.hub=a.hub),
  'users',(SELECT jsonb_agg(to_jsonb(u) ORDER BY u.username) FROM public.workspace_user u WHERE u.hub=a.hub),
  'policies',(SELECT jsonb_agg(to_jsonb(p) ORDER BY p.id) FROM public.workspace_policy p WHERE p.hub=a.hub),
  'identities',(SELECT jsonb_agg(to_jsonb(i) ORDER BY i.login) FROM public.research_identity i
    JOIN public.workspace_controller c ON c.environment=i.environment AND c.project=i.project WHERE c.hub=a.hub),
  'datasets',(SELECT jsonb_agg(to_jsonb(d) ORDER BY d.dataset) FROM public.research_dataset_policy d),
  'data_grants',(SELECT jsonb_agg(to_jsonb(g) ORDER BY g.login,g.dataset) FROM public.research_dataset_grant g),
  'publication_data',(SELECT jsonb_agg(to_jsonb(d) ORDER BY d.login,d.dataset) FROM public.publication_dataset d),
  'capabilities',(SELECT jsonb_agg(to_jsonb(c) ORDER BY c.login,c.capability) FROM public.publication_capability c),
  'grants',(SELECT jsonb_agg(to_jsonb(g) ORDER BY g.kind,g.target) FROM public.dashboard_grant g WHERE g.app_id=a.id),
  'groups',(SELECT jsonb_agg(to_jsonb(g) ORDER BY g.id) FROM public.dashboard_group g WHERE g.hub=a.hub),
  'members',(SELECT jsonb_agg(to_jsonb(m) ORDER BY m.group_id,m.username) FROM public.dashboard_group_member m WHERE m.hub=a.hub)
 )::text,'UTF8')),'hex') FROM public.dashboard_release r
 JOIN public.dashboard_app a ON a.id=r.app_id JOIN public.dashboard_review v ON v.release_id=r.id
 WHERE r.id=rid AND v.id=review
$$;

CREATE FUNCTION dashboard_candidate_start(h TEXT,actor TEXT,app TEXT,review TEXT,expected BIGINT,request TEXT)
 RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.dashboard_app; v public.dashboard_review; r public.dashboard_release;
 c public.dashboard_candidate; body JSONB; selected TEXT; BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard publication denied'; END IF;
 PERFORM public.dashboard_lock(h,TRUE);
 SELECT * INTO c FROM public.dashboard_candidate WHERE id=request;
 IF FOUND THEN
  IF (c.hub,c.app_id,c.actor,c.review_id,c.expected_version) IS DISTINCT FROM (h,app,actor,review,expected)
  THEN RAISE EXCEPTION 'dashboard request conflict'; END IF;
  RETURN to_jsonb(c)||jsonb_build_object('created',FALSE);
 END IF;
 IF EXISTS(SELECT 1 FROM public.dashboard_change WHERE request_id=request)
 THEN RAISE EXCEPTION 'dashboard request conflict'; END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE id=app AND hub=h FOR UPDATE;
 SELECT * INTO v FROM public.dashboard_review WHERE id=review;
 SELECT * INTO r FROM public.dashboard_release WHERE id=v.release_id AND app_id=app;
 body:=r.authorization_envelope;
 IF a.version<>expected OR a.state='recovery_blocked' OR r.id IS NULL
 OR NOT public.dashboard_review_live(review) OR v.expires_at<=clock_timestamp()
 OR NOT public.dashboard_release_live(r.id)
 OR body->>'readiness_metrics_sha256' IS NULL
 OR body->>'readiness_metrics_sha256' !~ '^[0-9a-f]{64}$'
 THEN RAISE EXCEPTION 'dashboard candidate stale or denied'; END IF;
 SELECT key INTO selected FROM jsonb_each(body->'data_bindings') ORDER BY key LIMIT 1;
 INSERT INTO public.dashboard_candidate(id,hub,app_id,actor,review_id,release_id,expected_version,
  account,authority_hash,deadline)
 VALUES(request,h,app,actor,review,r.id,expected,selected,public.dashboard_authority_hash(r.id,review),
  clock_timestamp()+make_interval(secs=>least(120,coalesce((body->'limits'->>'cold_seconds')::integer,120))))
 RETURNING * INTO c;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,actor,app,
  'dashboard_candidate_start',NULL,r.sha256,clock_timestamp());
 RETURN to_jsonb(c)||jsonb_build_object('created',TRUE);
END $$;

CREATE FUNCTION dashboard_candidate_live(cid TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.dashboard_candidate c JOIN public.dashboard_review v ON v.id=c.review_id
 WHERE c.id=cid AND c.state='checking' AND NOT c.cancel_requested AND c.deadline>clock_timestamp()
 AND v.expires_at>clock_timestamp() AND public.dashboard_review_live(c.review_id)
 AND public.dashboard_release_live(c.release_id)
 AND EXISTS(SELECT 1 FROM public.workspace_user w
  JOIN public.research_identity i ON i.login=w.research_login
  JOIN public.workspace_policy p ON p.id=w.policy_id
  JOIN public.workspace_controller wc ON wc.hub=w.hub
  WHERE w.username=c.actor AND w.hub=c.hub AND w.enabled AND i.enabled AND wc.enabled
  AND i.environment=wc.environment AND i.project=wc.project
  AND i.environment=w.binding->'analysis'->>'environment'
  AND i.project=w.binding->'analysis'->>'project'
  AND i.principal=w.binding->'analysis'->>'principal' AND p.hub=w.hub)
 AND EXISTS(SELECT 1 FROM public.dashboard_app a WHERE a.id=c.app_id AND a.hub=c.hub AND a.owner=c.actor)
 AND c.authority_hash=public.dashboard_authority_hash(c.release_id,c.review_id))
$$;

CREATE FUNCTION dashboard_probe_authorize(cid TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.dashboard_candidate c JOIN public.workspace_user u ON u.username=c.account
 WHERE c.id=cid AND u.research_login=session_user AND current_setting('role')='none'
 AND public.dashboard_candidate_live(cid))
$$;

CREATE FUNCTION dashboard_candidate_attempt(cid TEXT,attempt TEXT) RETURNS VOID LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 UPDATE public.dashboard_candidate SET attempt_id=attempt WHERE id=cid AND public.workspace_controlled(hub)
 AND state='checking' AND attempt_id IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'dashboard admission binding denied'; END IF;
END $$;

CREATE FUNCTION dashboard_candidate_finish(cid TEXT,digest TEXT,authenticated BOOLEAN) RETURNS VOID
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE c public.dashboard_candidate; expected TEXT; BEGIN
 SELECT * INTO c FROM public.dashboard_candidate WHERE id=cid;
 IF NOT public.workspace_controlled(c.hub) THEN RAISE EXCEPTION 'dashboard readiness denied'; END IF;
 PERFORM public.dashboard_lock(c.hub,TRUE);
 SELECT r.authorization_envelope->>'readiness_metrics_sha256' INTO expected
 FROM public.dashboard_release r WHERE r.id=c.release_id;
 IF authenticated IS DISTINCT FROM TRUE OR digest IS DISTINCT FROM expected OR c.attempt_id IS NULL
 OR NOT public.dashboard_candidate_live(cid) THEN RAISE EXCEPTION 'dashboard readiness failed'; END IF;
 UPDATE public.dashboard_candidate SET state='ready',metrics_sha256=digest,
 ready_until=clock_timestamp()+interval '30 seconds' WHERE id=cid;
END $$;

CREATE FUNCTION dashboard_candidate_fail(cid TEXT,code TEXT DEFAULT 'candidate_unavailable') RETURNS VOID LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF code NOT IN ('candidate_unavailable','identity','image','source','network','admission','bundle',
 'container','probe','watchdog','cleanup','attestation','activation',
 'authority','authentication','notebook','query','result')
 THEN RAISE EXCEPTION 'invalid dashboard failure code'; END IF;
 UPDATE public.dashboard_candidate SET state='failed',failure_code=code
 WHERE id=cid AND public.workspace_controlled(hub) AND state IN ('checking','ready');
END $$;

ALTER FUNCTION dashboard_unpublish(TEXT,TEXT,TEXT,BIGINT,TEXT) RENAME TO _dashboard_unpublish_unchecked;
CREATE FUNCTION dashboard_unpublish(h TEXT,actor TEXT,app TEXT,expected BIGINT,request TEXT)
 RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard unpublish denied'; END IF;
 PERFORM public.dashboard_lock(h,TRUE);
 IF EXISTS(SELECT 1 FROM public.dashboard_candidate WHERE id=request)
 THEN RAISE EXCEPTION 'dashboard request conflict'; END IF;
 RETURN public._dashboard_unpublish_unchecked(h,actor,app,expected,request);
END $$;

CREATE FUNCTION dashboard_candidate_cancel(h TEXT,actor TEXT,app TEXT,cid TEXT) RETURNS VOID LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard cancellation denied'; END IF;
 UPDATE public.dashboard_candidate SET cancel_requested=TRUE WHERE id=cid AND hub=h AND app_id=app
 AND state IN ('checking','ready');
END $$;

ALTER FUNCTION dashboard_activate(TEXT,TEXT,TEXT,TEXT,BIGINT,TEXT) RENAME TO _dashboard_activate_unchecked;
DO $$ DECLARE c RECORD; BEGIN
 FOR c IN SELECT login FROM public.workspace_controller LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION _dashboard_activate_unchecked(TEXT,TEXT,TEXT,TEXT,BIGINT,TEXT) FROM %I',c.login);
  EXECUTE format('REVOKE ALL ON FUNCTION _dashboard_unpublish_unchecked(TEXT,TEXT,TEXT,BIGINT,TEXT) FROM %I',c.login);
 END LOOP;
END $$;
CREATE FUNCTION dashboard_activate(h TEXT,actor TEXT,app TEXT,review TEXT,expected BIGINT,request TEXT)
 RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE c public.dashboard_candidate; result BIGINT; BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard activation denied'; END IF;
 PERFORM public.dashboard_lock(h,TRUE);
 IF EXISTS(SELECT 1 FROM public.dashboard_change WHERE request_id=request) THEN
  RETURN public._dashboard_activate_unchecked(h,actor,app,review,expected,request);
 END IF;
 SELECT * INTO c FROM public.dashboard_candidate WHERE id=request FOR UPDATE;
 IF (c.hub,c.actor,c.app_id,c.review_id,c.expected_version) IS DISTINCT FROM (h,actor,app,review,expected)
 OR c.state IS DISTINCT FROM 'ready' OR c.cancel_requested OR c.ready_until<=clock_timestamp()
 OR c.authority_hash IS DISTINCT FROM public.dashboard_authority_hash(c.release_id,c.review_id)
 THEN RAISE EXCEPTION 'dashboard activation requires current candidate readiness'; END IF;
 result:=public._dashboard_activate_unchecked(h,actor,app,review,expected,request);
 UPDATE public.dashboard_candidate SET state='committed' WHERE id=request;
 RETURN result;
END $$;

CREATE FUNCTION dashboard_manage_status(h TEXT,actor TEXT,app TEXT) RETURNS JSONB LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.dashboard_app; BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard status denied'; END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE hub=h AND id=app;
 RETURN to_jsonb(a)||jsonb_build_object('url','/hub/dashboards/'||app,
 'session_policy','Existing viewer state resets on deployment; reconnect at the stable URL.',
 'candidates',(SELECT coalesce(jsonb_agg(jsonb_build_object('id',c.id,'state',c.state,
 'release',c.release_id,'expected_version',c.expected_version,'created_at',c.created_at,
 'cancel_requested',c.cancel_requested,'failure_code',c.failure_code) ORDER BY c.created_at DESC),'[]'::jsonb)
 FROM (SELECT * FROM public.dashboard_candidate WHERE app_id=app ORDER BY created_at DESC LIMIT 20) c));
END $$;

DO $$ DECLARE f RECORD; target RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure::text AS signature FROM pg_proc
 WHERE pronamespace='public'::regnamespace AND (starts_with(proname,'dashboard_') OR proname IN ('_dashboard_activate_unchecked','_dashboard_unpublish_unchecked')) LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
 FOR target IN SELECT DISTINCT u.research_login FROM public.dashboard_viewer dv JOIN public.workspace_user u ON u.username=dv.account LOOP
  EXECUTE format('GRANT EXECUTE ON FUNCTION dashboard_probe_authorize(TEXT) TO %I',target.research_login);
 END LOOP;
END $$;
COMMIT;
