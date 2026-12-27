-- Owner migration after research governance/publication; runtime users receive no DDL.
BEGIN;
CREATE TABLE workspace_controller (
 login TEXT PRIMARY KEY, hub TEXT NOT NULL UNIQUE, environment TEXT NOT NULL,
 project TEXT NOT NULL, enabled BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE workspace_policy (
 id TEXT PRIMARY KEY, hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 policy JSONB NOT NULL, sha256 TEXT NOT NULL
 CHECK(encode(sha256(convert_to(policy::text,'UTF8')),'hex')=sha256)
);
CREATE TABLE workspace_user (
 username TEXT PRIMARY KEY CHECK(username~'^[a-z][a-z0-9_]{0,62}$'),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 issuer TEXT NOT NULL, subject TEXT NOT NULL, uid BIGINT NOT NULL UNIQUE CHECK(uid>=100001),
 research_login TEXT NOT NULL UNIQUE REFERENCES research_identity(login),
 policy_id TEXT NOT NULL REFERENCES workspace_policy(id), binding JSONB NOT NULL,
 binding_exact TEXT NOT NULL CHECK(octet_length(binding_exact)<=200000 AND binding_exact::jsonb=binding),
 enabled BOOLEAN NOT NULL DEFAULT FALSE, revoked_at TIMESTAMPTZ,
 UNIQUE(issuer,subject)
);
CREATE TABLE workspace_operator (
 username TEXT PRIMARY KEY REFERENCES workspace_user(username)
);
CREATE TABLE workspace_session (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),
 username TEXT NOT NULL REFERENCES workspace_user(username),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub), policy_id TEXT NOT NULL REFERENCES workspace_policy(id),
 created_at TIMESTAMPTZ NOT NULL, deadline TIMESTAMPTZ NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('starting','running','stopping','stopped','revoked','failed','ttl','idle')),
 container_id TEXT, attempt_id TEXT, last_checkpoint TEXT,
 stopped_at TIMESTAMPTZ, CHECK(deadline>created_at)
);
CREATE UNIQUE INDEX workspace_one_live ON workspace_session(username)
 WHERE status IN ('starting','running','stopping');
CREATE TABLE workspace_checkpoint (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'), username TEXT NOT NULL REFERENCES workspace_user(username),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 session_id TEXT NOT NULL REFERENCES workspace_session(id),
 publication_id TEXT NOT NULL UNIQUE REFERENCES publication_record(id),
 created_at TIMESTAMPTZ NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE workspace_share (
 id TEXT PRIMARY KEY, hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 owner TEXT NOT NULL REFERENCES workspace_user(username), version BIGINT NOT NULL DEFAULT 0,
 publication_id TEXT REFERENCES publication_record(id)
);
CREATE TABLE workspace_share_grant (
 share_id TEXT NOT NULL REFERENCES workspace_share(id), username TEXT NOT NULL REFERENCES workspace_user(username),
 mode TEXT NOT NULL CHECK(mode IN ('read','write')), PRIMARY KEY(share_id,username)
);
CREATE TABLE workspace_event (
 id TEXT PRIMARY KEY, hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 actor TEXT NOT NULL, target TEXT NOT NULL, operation TEXT NOT NULL,
 session_id TEXT, digest TEXT, created_at TIMESTAMPTZ NOT NULL
);
CREATE FUNCTION workspace_controlled(h TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.workspace_controller c WHERE c.hub=h AND c.login=session_user
 AND c.enabled AND current_setting('role')='none'
 AND NOT has_schema_privilege(session_user,'public','CREATE')
 AND NOT EXISTS(SELECT 1 FROM pg_roles r WHERE (r.rolsuper OR r.rolbypassrls OR r.rolcreaterole
 OR r.rolcreatedb OR r.rolname IN ('pg_read_all_data','pg_write_all_data','cloudsqlsuperuser','rds_superuser','azure_pg_admin'))
 AND pg_has_role(session_user,r.oid,'MEMBER')))
$$;
CREATE FUNCTION workspace_own(u TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.workspace_user w JOIN public.research_identity i ON i.login=w.research_login
 WHERE w.username=u AND i.login=session_user AND w.enabled AND i.enabled
 AND i.environment=w.binding->'analysis'->>'environment' AND i.project=w.binding->'analysis'->>'project'
 AND i.principal=w.binding->'analysis'->>'principal')
$$;
CREATE FUNCTION workspace_live(u TEXT,h TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.workspace_controlled(h) AND EXISTS(SELECT 1 FROM public.workspace_user w
 JOIN public.research_identity i ON i.login=w.research_login JOIN public.workspace_policy p ON p.id=w.policy_id
 JOIN public.workspace_controller c ON c.hub=w.hub
 WHERE w.username=u AND w.hub=h AND w.enabled AND i.enabled AND c.enabled
 AND i.environment=c.environment AND i.project=c.project
 AND i.environment=w.binding->'analysis'->>'environment' AND i.project=w.binding->'analysis'->>'project'
 AND i.principal=w.binding->'analysis'->>'principal' AND p.hub=w.hub)
$$;
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['workspace_controller','workspace_policy','workspace_user','workspace_operator',
 'workspace_session','workspace_checkpoint','workspace_share','workspace_share_grant','workspace_event'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;
CREATE POLICY broker ON workspace_controller FOR SELECT USING(login=session_user);
CREATE POLICY broker ON workspace_policy FOR SELECT USING(workspace_controlled(hub));
CREATE POLICY broker ON workspace_user FOR SELECT USING(workspace_controlled(hub) OR workspace_own(username));
CREATE POLICY broker ON workspace_operator FOR SELECT USING(EXISTS(SELECT 1 FROM workspace_user u WHERE u.username=workspace_operator.username));
CREATE POLICY broker ON workspace_session USING(workspace_controlled(hub)) WITH CHECK(workspace_controlled(hub));
CREATE POLICY broker ON workspace_checkpoint FOR SELECT USING(workspace_controlled(hub) OR workspace_own(username));
CREATE POLICY broker ON workspace_share FOR SELECT USING(workspace_controlled(hub));
CREATE POLICY broker ON workspace_share_grant FOR SELECT USING(EXISTS(SELECT 1 FROM workspace_share s WHERE s.id=share_id));
CREATE POLICY broker ON workspace_event FOR SELECT USING(workspace_controlled(hub) OR workspace_own(target));
CREATE POLICY broker_insert ON workspace_event FOR INSERT WITH CHECK(workspace_controlled(hub));
-- Canonical source checkpoints reuse REX-005 retention/holds/restore-before-purge.
CREATE FUNCTION workspace_checkpoint_put(h TEXT,u TEXT,sid TEXT,body BYTEA) RETURNS TEXT
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE w public.workspace_user; p public.publication_policy; c public.workspace_controller;
 policy JSONB; rid TEXT:=replace(gen_random_uuid()::text,'-',''); checkpoint TEXT:=replace(gen_random_uuid()::text,'-',''); dg TEXT; now_at TIMESTAMPTZ:=clock_timestamp();
BEGIN
 IF NOT public.workspace_live(u,h) THEN RAISE EXCEPTION 'workspace identity denied'; END IF;
 SELECT * INTO c FROM public.workspace_controller WHERE hub=h FOR SHARE;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||c.environment||'/'||c.project,0));
 SELECT * INTO w FROM public.workspace_user WHERE username=u AND hub=h FOR SHARE;
 IF NOT public.workspace_live(u,h) THEN RAISE EXCEPTION 'workspace identity denied'; END IF;
 SELECT wp.policy INTO policy FROM public.workspace_policy wp WHERE wp.id=w.policy_id FOR SHARE;
 SELECT * INTO p FROM public.publication_policy WHERE id=policy->>'retention_policy'
 AND environment=c.environment AND project=c.project AND lifecycle IN ('active','scratch') FOR SHARE;
 IF NOT FOUND OR body IS NULL OR octet_length(body)>16000000
 OR NOT EXISTS(SELECT 1 FROM public.workspace_session WHERE id=sid AND username=u AND hub=h)
 THEN RAISE EXCEPTION 'workspace checkpoint policy denied'; END IF;
 dg:=encode(sha256(body),'hex');
 INSERT INTO public.publication_record VALUES(rid,c.environment,c.project,w.research_login,
 w.binding->'analysis'->>'principal','scratch',p.id,p.lifecycle,dg,body,
 jsonb_build_object('workspace',u,'session_id',sid,'checkpoint',checkpoint), '[]',NULL,
 now_at,now_at+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE now_at+p.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.workspace_checkpoint VALUES(checkpoint,u,h,sid,rid,now_at,dg);
 UPDATE public.workspace_session SET last_checkpoint=checkpoint WHERE id=sid AND username=u AND hub=h;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,u,u,'checkpoint',sid,dg,now_at);
 RETURN checkpoint;
END $$;
CREATE FUNCTION workspace_checkpoint_get(h TEXT,u TEXT,cid TEXT) RETURNS BYTEA
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE body BYTEA; BEGIN
 IF NOT public.workspace_live(u,h) THEN RAISE EXCEPTION 'workspace identity denied'; END IF;
 SELECT p.payload INTO body FROM public.workspace_checkpoint c JOIN public.publication_record p ON p.id=c.publication_id
 WHERE c.id=cid AND c.username=u AND c.hub=h AND p.payload IS NOT NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'workspace checkpoint unavailable'; END IF;
 RETURN body;
END $$;
CREATE FUNCTION workspace_revoke(h TEXT,actor TEXT,target TEXT) RETURNS VOID
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.workspace_live(actor,h) OR NOT EXISTS(SELECT 1 FROM public.workspace_operator WHERE username=actor)
 THEN RAISE EXCEPTION 'workspace operator denied'; END IF;
 UPDATE public.workspace_user SET enabled=FALSE,revoked_at=clock_timestamp() WHERE hub=h AND username=target;
 IF NOT FOUND THEN RAISE EXCEPTION 'workspace target denied'; END IF;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,actor,target,'revoke',NULL,NULL,clock_timestamp());
END $$;
CREATE FUNCTION workspace_share_put(h TEXT,actor TEXT,sid TEXT,expected BIGINT,cid TEXT,body BYTEA) RETURNS BIGINT
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE s public.workspace_share; c public.workspace_checkpoint; home public.publication_record;
 u public.workspace_user; p public.publication_policy; hc public.workspace_controller;
 data JSONB; original JSONB; rid TEXT:=replace(gen_random_uuid()::text,'-',''); dg TEXT; moment TIMESTAMPTZ:=clock_timestamp();
BEGIN
 IF NOT public.workspace_live(actor,h) THEN RAISE EXCEPTION 'workspace identity denied'; END IF;
 SELECT * INTO hc FROM public.workspace_controller WHERE hub=h;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||hc.environment||'/'||hc.project,0));
 SELECT * INTO s FROM public.workspace_share WHERE id=sid AND hub=h FOR UPDATE;
 IF NOT FOUND OR s.version<>expected OR NOT (s.owner=actor OR EXISTS(SELECT 1 FROM public.workspace_share_grant
 WHERE share_id=sid AND username=actor AND mode='write')) THEN RAISE EXCEPTION 'workspace share write denied or conflicting'; END IF;
 SELECT * INTO c FROM public.workspace_checkpoint WHERE id=cid AND username=actor AND hub=h;
 IF NOT FOUND THEN RAISE EXCEPTION 'workspace checkpoint denied'; END IF;
 SELECT * INTO home FROM public.publication_record WHERE id=c.publication_id AND payload IS NOT NULL FOR SHARE;
 IF NOT FOUND OR body IS NULL OR octet_length(body)>16000000 THEN RAISE EXCEPTION 'workspace source unavailable'; END IF;
 data:=convert_from(body,'UTF8')::jsonb;original:=convert_from(home.payload,'UTF8')::jsonb;
 IF data-'files' IS DISTINCT FROM original-'files' OR jsonb_typeof(data->'files') IS DISTINCT FROM 'object'
 OR NOT EXISTS(SELECT 1 FROM jsonb_each(data->'files')) OR EXISTS(SELECT 1 FROM jsonb_each(data->'files') f
 WHERE original->'files'->f.key IS DISTINCT FROM f.value) THEN RAISE EXCEPTION 'workspace selected source mismatch'; END IF;
 SELECT * INTO p FROM public.publication_policy WHERE id=home.policy_id FOR SHARE;
 SELECT * INTO u FROM public.workspace_user WHERE username=actor;
 dg:=encode(sha256(body),'hex');
 INSERT INTO public.publication_record VALUES(rid,home.environment,home.project,u.research_login,
 u.binding->'analysis'->>'principal','scratch',p.id,p.lifecycle,dg,body,jsonb_build_object('workspace_share',sid,'version',s.version+1,'author',actor),
 '[]',NULL,moment,moment+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE moment+p.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.publication_reference VALUES(rid,home.id);
 UPDATE public.workspace_share SET version=s.version+1,publication_id=rid WHERE id=sid;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,actor,sid,'share_write',NULL,dg,moment);
 RETURN s.version+1;
END $$;
CREATE FUNCTION workspace_share_get(h TEXT,actor TEXT,sid TEXT) RETURNS BYTEA
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE body BYTEA; BEGIN
 IF NOT public.workspace_live(actor,h) THEN RAISE EXCEPTION 'workspace identity denied'; END IF;
 SELECT p.payload INTO body FROM public.workspace_share s JOIN public.publication_record p ON p.id=s.publication_id
 WHERE s.id=sid AND s.hub=h AND p.payload IS NOT NULL AND (s.owner=actor OR EXISTS(
 SELECT 1 FROM public.workspace_share_grant WHERE share_id=sid AND username=actor));
 IF NOT FOUND THEN RAISE EXCEPTION 'workspace share read denied'; END IF;
 RETURN body;
END $$;

DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND starts_with(proname,'workspace_') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
