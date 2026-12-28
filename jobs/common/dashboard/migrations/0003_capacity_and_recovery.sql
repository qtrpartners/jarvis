-- Optional owner-approved shared capacity; defaults and daily charges are unchanged.
BEGIN;
CREATE INDEX dashboard_query_completion ON workspace_event(session_id,operation);
CREATE TABLE resource_capacity (
 scope TEXT PRIMARY KEY CHECK(scope IN ('dev','stage','prod')),
 config JSONB NOT NULL, sha256 TEXT NOT NULL
 CHECK(encode(sha256(convert_to(config::text,'UTF8')),'hex')=sha256)
);
REVOKE ALL ON resource_capacity FROM PUBLIC;
ALTER TABLE resource_capacity ENABLE ROW LEVEL SECURITY;
ALTER TABLE resource_capacity FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
 EXECUTE format('CREATE POLICY owner_maintenance ON resource_capacity TO %I USING(true) WITH CHECK(true)',current_user);
END $$;
CREATE FUNCTION resource_scope_capacity(selected TEXT) RETURNS JSONB LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT config FROM public.resource_capacity WHERE scope=selected
$$;
-- Capacity is nonsecret. Only the schema owner can create/change a record;
-- workers can read it but cannot select a different ledger or evade its lock.
REVOKE ALL ON FUNCTION resource_scope_capacity(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION resource_scope_capacity(TEXT) TO PUBLIC;

ALTER FUNCTION dashboard_authority_hash(TEXT,TEXT) RENAME TO _dashboard_authority_hash_base;
CREATE FUNCTION dashboard_authority_hash(rid TEXT,review TEXT) RETURNS TEXT LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT encode(sha256(convert_to(public._dashboard_authority_hash_base(rid,review)||'/'||
  coalesce(public.resource_scope_capacity(c.environment)::text,'default'),'UTF8')),'hex')
 FROM public.dashboard_release r JOIN public.dashboard_app a ON a.id=r.app_id
 JOIN public.workspace_controller c ON c.hub=a.hub WHERE r.id=rid
$$;
REVOKE ALL ON FUNCTION dashboard_authority_hash(TEXT,TEXT) FROM PUBLIC;

CREATE OR REPLACE FUNCTION dashboard_keep_active_hold() RETURNS TRIGGER LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF starts_with(OLD.ticket,'dashboard_active:') AND (TG_OP='DELETE' OR NEW.released_at IS NOT NULL)
 AND EXISTS(SELECT 1 FROM public.dashboard_app a JOIN public.dashboard_release r ON r.id=a.active_release
 WHERE a.state IN ('active','recovery_blocked') AND r.publication_id=OLD.record_id
 AND OLD.ticket='dashboard_active:'||a.id)
 THEN RAISE EXCEPTION 'active or recovering dashboard release cannot lose its retention hold'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW;
END $$;
COMMIT;
