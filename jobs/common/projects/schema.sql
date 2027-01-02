-- Additive owner migration after workspace/governance/publication authorities.
BEGIN;
CREATE TABLE team_project (
 hub TEXT NOT NULL REFERENCES workspace_controller(hub), id TEXT NOT NULL,
 environment TEXT NOT NULL CHECK(environment IN ('dev','stage','prod')),
 body JSONB NOT NULL CHECK(octet_length(body::text)<=12000
  AND body->>'hub'=hub AND body->>'id'=id AND body->>'environment'=environment),
 version BIGINT NOT NULL CHECK(version BETWEEN 1 AND 9007199254740991),
 PRIMARY KEY(hub,id)
);
CREATE TABLE team_project_grant (
 hub TEXT NOT NULL, project TEXT NOT NULL,
 username TEXT NOT NULL REFERENCES workspace_user(username), enabled BOOLEAN NOT NULL,
 PRIMARY KEY(hub,project,username),
 FOREIGN KEY(hub,project) REFERENCES team_project(hub,id)
);
CREATE TABLE team_project_event (
 id TEXT PRIMARY KEY, hub TEXT NOT NULL, project TEXT NOT NULL,
 actor TEXT NOT NULL, operation TEXT NOT NULL, version BIGINT NOT NULL,
 details JSONB NOT NULL CHECK(octet_length(details::text)<=12000),
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(hub,project) REFERENCES team_project(hub,id)
);
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['team_project','team_project_grant','team_project_event'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;
CREATE FUNCTION team_project_allowed(h TEXT,a TEXT,p TEXT) RETURNS BOOLEAN
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.workspace_live(a,h) AND EXISTS(
  SELECT 1 FROM public.team_project t JOIN public.workspace_controller c ON c.hub=t.hub
  JOIN public.workspace_user u ON u.username=a AND u.hub=t.hub
  WHERE t.hub=h AND t.id=p AND c.project=p AND c.environment=t.environment
  AND t.body->>'enabled'='true' AND NOT starts_with(u.issuer,'jarvis-dashboard/')
  AND (a=t.body->>'owner' OR a=t.body->>'backup_owner' OR EXISTS(
   SELECT 1 FROM public.team_project_grant g
   WHERE g.hub=h AND g.project=p AND g.username=a AND g.enabled)))
$$;
CREATE FUNCTION team_project_read(h TEXT,a TEXT,p TEXT) RETURNS JSONB
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT t.body||jsonb_build_object('version',t.version) FROM public.team_project t
 WHERE t.hub=h AND t.id=p AND public.team_project_allowed(h,a,p)
$$;
CREATE FUNCTION team_project_dataset(h TEXT,a TEXT,p TEXT,d TEXT)
 RETURNS JSONB LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT jsonb_build_object('purpose',i.purpose,'rule',jsonb_build_object(
  'revision',policy.revision,'mapping_hash',policy.mapping_hash,
  'classification',policy.classification,'fields',policy.fields::jsonb,
  'restrictions',policy.restrictions::jsonb,'destinations',policy.destinations::jsonb,
  'operations',g.operations::jsonb,'columns',g.columns_json::jsonb,
  'max_rows',g.max_rows,'bulk_rows',g.bulk_rows))
  FROM public.workspace_user u JOIN public.research_identity i ON i.login=u.research_login
  JOIN public.research_dataset_grant g ON g.login=i.login
  JOIN public.research_dataset_policy policy ON policy.environment=i.environment AND policy.dataset=g.dataset
  JOIN public.team_project t ON t.hub=u.hub AND t.id=i.project AND t.environment=i.environment
  WHERE public.team_project_allowed(h,a,p)
  AND u.hub=h AND u.username=a AND i.enabled AND i.project=p AND g.dataset=d
$$;
CREATE FUNCTION team_project_checkpoints(h TEXT,a TEXT,p TEXT,needle TEXT) RETURNS TABLE(id TEXT,sha256 TEXT)
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT c.id,c.sha256 FROM public.workspace_checkpoint c
 JOIN public.publication_record r ON r.id=c.publication_id
 JOIN public.team_project t ON t.hub=c.hub AND t.environment=r.environment AND t.id=r.project
 WHERE c.hub=h AND c.username=a AND t.id=p AND public.team_project_allowed(h,a,p)
 AND r.payload IS NOT NULL AND r.sha256=c.sha256
 AND strpos(lower('Source checkpoint '||c.id),lower(needle))>0
 ORDER BY c.created_at DESC,c.id LIMIT 101
$$;
DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc
 WHERE pronamespace='public'::regnamespace AND proname IN
 ('team_project_allowed','team_project_read','team_project_dataset','team_project_checkpoints') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
