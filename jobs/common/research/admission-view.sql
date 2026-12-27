-- Owner-operated, optional read projection in the existing admission database.
-- Does not update reservations, policy revisions or existing worker grants.
BEGIN;
CREATE TABLE research_admission_identity (
 login TEXT PRIMARY KEY, environment TEXT NOT NULL CHECK(environment IN ('dev','stage','prod')),
 project TEXT NOT NULL, principal TEXT NOT NULL
);
REVOKE ALL ON research_admission_identity FROM PUBLIC;
CREATE VIEW research_admission_view WITH(security_barrier=true) AS
 SELECT a.id,a.scope,a.class,a.day,a.cpu_seconds,a.memory_seconds,a.status,a.labels
 FROM resource_attempt a JOIN research_admission_identity i ON i.login=session_user
 AND a.scope=i.environment
 AND a.labels::jsonb->>'cost_project'=lower(i.project)
 AND a.labels::jsonb->>'cost_owner'=lower(i.principal);
REVOKE ALL ON research_admission_view FROM PUBLIC;
COMMIT;
-- Give each dedicated per-user observer LOGIN USAGE(public) and SELECT on ONLY
-- research_admission_view, never on resource_attempt or the identity mapping.
-- Bind its exact Source/profile hash in the authority's source_logins['admission'].
-- The owner provisions/revokes the mapping. No notebook role receives owner rights.
