-- Owner-only additive migration after project/workspace/publication authorities.
BEGIN;
CREATE TABLE agent_control (
 hub TEXT NOT NULL,project TEXT NOT NULL,epoch TEXT NOT NULL CHECK(epoch~'^[0-9a-f]{32}$'),
 enabled BOOLEAN NOT NULL DEFAULT TRUE,PRIMARY KEY(hub,project),
 FOREIGN KEY(hub,project) REFERENCES team_project(hub,id)
);
CREATE TABLE agent_policy (
 hub TEXT NOT NULL,project TEXT NOT NULL,id TEXT NOT NULL,body JSONB NOT NULL,
 sha256 TEXT NOT NULL,enabled BOOLEAN NOT NULL DEFAULT TRUE,PRIMARY KEY(hub,project,id),
 CHECK(octet_length(body::text)<=64000 AND body->>'id'=id AND body->>'hub'=hub
 AND body->>'project'=project AND body->>'classification'='synthetic'
 AND body->>'model_access'='disabled'),
 FOREIGN KEY(hub,project) REFERENCES agent_control(hub,project)
);
CREATE TABLE agent_grant (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),hub TEXT NOT NULL,project TEXT NOT NULL,
 human TEXT NOT NULL,policy_id TEXT NOT NULL,policy_sha256 TEXT NOT NULL,token_sha256 TEXT NOT NULL UNIQUE,
 binding JSONB NOT NULL,request_sha256 TEXT NOT NULL,expires_at TIMESTAMPTZ NOT NULL,
 calls INTEGER NOT NULL DEFAULT 0,revoked BOOLEAN NOT NULL DEFAULT FALSE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 CHECK(token_sha256~'^[0-9a-f]{64}$' AND octet_length(binding::text)<=64000),
 FOREIGN KEY(hub,project,policy_id) REFERENCES agent_policy(hub,project,id)
);
CREATE TABLE agent_event (
 id TEXT PRIMARY KEY,hub TEXT NOT NULL,project TEXT NOT NULL,human TEXT NOT NULL,
 grant_id TEXT,kind TEXT NOT NULL,version TEXT,created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['agent_control','agent_policy','agent_grant','agent_event'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;

CREATE FUNCTION agent_binding(h TEXT,a TEXT,p TEXT) RETURNS JSONB
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE b JSONB; u public.workspace_user; w JSONB; s public.workspace_session; identity JSONB;
 c public.workspace_checkpoint; pr public.publication_record; t public.team_project; epoch TEXT;
BEGIN
 IF NOT public.team_project_allowed(h,a,p) THEN RETURN NULL; END IF;
 SELECT x.epoch INTO epoch FROM public.agent_control x WHERE hub=h AND project=p AND enabled;
 IF NOT FOUND THEN RETURN NULL; END IF;
 SELECT * INTO t FROM public.team_project WHERE hub=h AND id=p AND environment IN ('dev','stage');
 IF NOT FOUND THEN RETURN NULL; END IF;
 SELECT * INTO u FROM public.workspace_user WHERE hub=h AND username=a AND enabled;
 SELECT to_jsonb(i) INTO identity FROM public.research_identity i WHERE login=u.research_login;
 SELECT policy INTO w FROM public.workspace_policy WHERE id=u.policy_id;
 SELECT * INTO s FROM public.workspace_session WHERE hub=h AND username=a
 ORDER BY created_at DESC,id DESC LIMIT 1;
 IF NOT FOUND OR s.status NOT IN ('running','stopped') OR s.policy_id<>u.policy_id
 OR (s.status='running' AND s.deadline<=clock_timestamp()) THEN RETURN NULL; END IF;
 SELECT * INTO c FROM public.workspace_checkpoint WHERE hub=h AND username=a
 ORDER BY created_at DESC,id DESC LIMIT 1;
 IF NOT FOUND THEN RETURN NULL; END IF;
 SELECT * INTO pr FROM public.publication_record WHERE id=c.publication_id AND payload IS NOT NULL
 AND sha256=c.sha256 AND encode(sha256(payload),'hex')=c.sha256
 AND (expires_at IS NULL OR expires_at>clock_timestamp());
 IF NOT FOUND THEN RETURN NULL; END IF;
 b:=jsonb_build_object('schema_version',1,'hub',h,'project',p,'environment',t.environment,
 'human',a,'uid',u.uid,'principal',u.binding->'analysis'->>'principal','project_version',t.version,
 'workspace_policy',u.policy_id,'profile',w->'profile','image',w->>'image',
 'session',s.id,'state',s.status,'checkpoint',jsonb_build_object('id',c.id,'version',c.sha256));
 RETURN b||jsonb_build_object('version',encode(sha256(convert_to(
 (b||jsonb_build_object('epoch',epoch,'user_binding',u.binding,'workspace_policy',w,
 'user_binding_exact',u.binding_exact,'revoked_at',u.revoked_at,'identity',identity,
 'session_deadline',s.deadline))::text,'UTF8')),'hex'));
END $$;

CREATE FUNCTION agent_options(h TEXT,a TEXT,p TEXT) RETURNS JSONB
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE b JSONB;
BEGIN
 b:=public.agent_binding(h,a,p);
 IF b IS NULL THEN RETURN NULL; END IF;
 RETURN jsonb_build_object('binding',b,'policies',coalesce((SELECT jsonb_agg(
 jsonb_build_object('definition',x.body,'sha256',x.sha256) ORDER BY x.id)
 FROM public.agent_policy x WHERE x.hub=h AND x.project=p AND x.enabled
 AND x.body->>'human'=a AND x.body->>'environment'=b->>'environment'
 AND x.body->'checkpoints' @> jsonb_build_array(b->'checkpoint')),'[]'::jsonb));
END $$;

CREATE FUNCTION agent_current(h TEXT,digest TEXT,cap TEXT DEFAULT NULL) RETURNS JSONB
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.agent_grant; x public.agent_policy; b JSONB;
BEGIN
 IF NOT public.workspace_controlled(h) THEN RETURN NULL; END IF;
 SELECT * INTO g FROM public.agent_grant WHERE hub=h AND token_sha256=digest
 AND NOT revoked AND expires_at>clock_timestamp();
 IF NOT FOUND THEN RETURN NULL; END IF;
 SELECT * INTO x FROM public.agent_policy WHERE hub=h AND project=g.project AND id=g.policy_id AND enabled;
 IF NOT FOUND OR x.sha256<>g.policy_sha256 OR g.calls>(x.body->>'max_calls')::integer
 OR (cap IS NOT NULL AND NOT (x.body->'capabilities' ? cap)) THEN RETURN NULL; END IF;
 b:=public.agent_binding(h,g.human,g.project);
 IF b IS NULL OR b->>'version'<>g.binding->>'version'
 OR NOT (x.body->'checkpoints' @> jsonb_build_array(b->'checkpoint'))
 THEN RETURN NULL; END IF;
 RETURN jsonb_build_object('schema_version',1,'id',g.id,'binding',b,'policy',x.body,'policy_sha256',g.policy_sha256,
 'expires_at',g.expires_at,'calls',g.calls,'revoked',g.revoked);
END $$;

CREATE FUNCTION agent_create(h TEXT,a TEXT,p TEXT,request JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE b JSONB; x public.agent_policy; g public.agent_grant; dg TEXT;
BEGIN
 PERFORM 1 FROM public.team_project WHERE hub=h AND id=p FOR SHARE;
 PERFORM 1 FROM public.agent_control WHERE hub=h AND project=p AND enabled FOR SHARE;
 b:=public.agent_binding(h,a,p);
 SELECT * INTO x FROM public.agent_policy WHERE hub=h AND project=p AND id=request->>'policy' AND enabled FOR SHARE;
 IF b IS NULL OR NOT FOUND OR x.body->>'human'<>a
 OR b->>'environment'<>x.body->>'environment'
 OR NOT (x.body->'checkpoints' @> jsonb_build_array(b->'checkpoint'))
 THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 IF b->>'version' IS DISTINCT FROM request->>'binding_version'
 THEN RAISE EXCEPTION 'agent binding changed' USING ERRCODE='40001'; END IF;
 IF request->>'id' IS NULL OR request->>'id'!~'^[0-9a-f]{32}$'
 OR request->>'token_sha256' IS NULL OR request->>'token_sha256'!~'^[0-9a-f]{64}$'
 OR (request->>'seconds')::integer NOT BETWEEN 30 AND (x.body->>'max_seconds')::integer
 THEN RAISE EXCEPTION 'invalid agent request' USING ERRCODE='22023'; END IF;
 dg:=encode(sha256(convert_to(request::text,'UTF8')),'hex');
 PERFORM pg_advisory_xact_lock(hashtextextended('agent_admission/'||h||'/'||p,0));
 PERFORM pg_advisory_xact_lock(hashtextextended('agent/'||(request->>'id'),0));
 SELECT * INTO g FROM public.agent_grant WHERE id=request->>'id' FOR UPDATE;
 IF FOUND THEN
  IF g.hub<>h OR g.human<>a OR g.project<>p OR g.request_sha256<>dg
  THEN RAISE EXCEPTION 'agent operation changed' USING ERRCODE='40001'; END IF;
 ELSE
  IF (SELECT count(*) FROM public.agent_grant WHERE hub=h AND human=a AND NOT revoked
  AND expires_at>clock_timestamp())>=4 OR
  (SELECT count(*) FROM public.agent_grant WHERE hub=h AND project=p)>=10000 THEN
   RAISE EXCEPTION 'agent active grant bound' USING ERRCODE='54000'; END IF;
  INSERT INTO public.agent_grant(id,hub,project,human,policy_id,policy_sha256,token_sha256,binding,request_sha256,expires_at)
  VALUES(request->>'id',h,p,a,x.id,x.sha256,request->>'token_sha256',b,dg,
  clock_timestamp()+(request->>'seconds')::integer*interval '1 second');
  INSERT INTO public.agent_event(id,hub,project,human,grant_id,kind,version)
  VALUES(replace(gen_random_uuid()::text,'-',''),h,p,a,request->>'id','grant',b->>'version');
 END IF;
 RETURN public.agent_current(h,request->>'token_sha256');
END $$;

CREATE FUNCTION agent_enter(h TEXT,digest TEXT,cap TEXT) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE result JSONB; g public.agent_grant; lim INTEGER;
BEGIN
 SELECT * INTO g FROM public.agent_grant WHERE hub=h AND token_sha256=digest FOR UPDATE;
 result:=public.agent_current(h,digest,cap);
 IF result IS NULL THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 lim:=(result->'policy'->>'max_calls')::integer;
 IF g.calls>=lim THEN RAISE EXCEPTION 'agent call bound' USING ERRCODE='54000'; END IF;
 UPDATE public.agent_grant SET calls=calls+1 WHERE id=g.id;
 INSERT INTO public.agent_event(id,hub,project,human,grant_id,kind,version)
 VALUES(replace(gen_random_uuid()::text,'-',''),h,g.project,g.human,g.id,cap,g.binding->>'version');
 RETURN public.agent_current(h,digest,cap);
END $$;

CREATE FUNCTION agent_source(h TEXT,digest TEXT) RETURNS BYTEA
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g JSONB;
BEGIN
 g:=public.agent_current(h,digest,'inspect.source');
 IF g IS NULL THEN RETURN NULL; END IF;
 RETURN public.workspace_checkpoint_get(h,g->'binding'->>'human',
 g->'binding'->'checkpoint'->>'id');
END $$;

CREATE FUNCTION agent_revoke(h TEXT,a TEXT,p TEXT,rid TEXT) RETURNS BOOLEAN
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.team_project_allowed(h,a,p)
 THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 UPDATE public.agent_grant SET revoked=TRUE WHERE id=rid AND hub=h AND project=p AND human=a;
 IF NOT FOUND THEN RAISE EXCEPTION 'agent unavailable' USING ERRCODE='P0002'; END IF;
 INSERT INTO public.agent_event(id,hub,project,human,grant_id,kind)
 VALUES(replace(gen_random_uuid()::text,'-',''),h,p,a,rid,'revoke');
 RETURN TRUE;
END $$;
DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND proname IN ('agent_binding','agent_options','agent_current','agent_create','agent_enter','agent_source','agent_revoke') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
