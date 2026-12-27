-- Owner-operated bootstrap in a DEDICATED governance database. No runtime DDL.
BEGIN;
CREATE TABLE research_identity (
 login TEXT PRIMARY KEY, principal TEXT NOT NULL, project TEXT NOT NULL,
 environment TEXT NOT NULL CHECK(environment IN ('dev','stage','prod')),
 purpose TEXT NOT NULL CHECK(purpose IN ('research','production','restricted','operations')),
 enabled BOOLEAN NOT NULL, source_logins TEXT NOT NULL
);
CREATE TABLE research_dataset_policy (
 environment TEXT NOT NULL, dataset TEXT NOT NULL, revision TEXT NOT NULL,
 mapping_hash TEXT NOT NULL, classification TEXT NOT NULL,
 fields TEXT NOT NULL, restrictions TEXT NOT NULL, destinations TEXT NOT NULL,
 PRIMARY KEY(environment,dataset)
);
CREATE TABLE research_dataset_grant (
 login TEXT NOT NULL REFERENCES research_identity(login), dataset TEXT NOT NULL,
 operations TEXT NOT NULL, columns_json TEXT NOT NULL,
 max_rows INTEGER NOT NULL CHECK(max_rows BETWEEN 1 AND 1000000),
 bulk_rows INTEGER NOT NULL CHECK(bulk_rows BETWEEN 1 AND max_rows),
 PRIMARY KEY(login,dataset)
);
CREATE TABLE research_approval (
 approval_id TEXT PRIMARY KEY, login TEXT NOT NULL REFERENCES research_identity(login),
 request_hash TEXT NOT NULL, rule_hash TEXT NOT NULL, max_rows INTEGER NOT NULL,
 expires_at TIMESTAMPTZ NOT NULL, revoked BOOLEAN NOT NULL DEFAULT FALSE,
 approver TEXT NOT NULL CHECK(approver <> login)
);
CREATE TABLE research_governance_event (
 event_id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL, recorded_at TIMESTAMPTZ NOT NULL,
 environment TEXT NOT NULL, principal TEXT NOT NULL, project TEXT NOT NULL,
 operation TEXT NOT NULL, dataset TEXT NOT NULL, request_hash TEXT NOT NULL,
 rule_hash TEXT, event TEXT NOT NULL, reason TEXT NOT NULL, rows_count INTEGER,
 destination_hash TEXT, artifact_sha256 TEXT, artifact_bytes BIGINT
);
CREATE INDEX research_governance_event_scope ON research_governance_event(environment,project,principal,dataset,event);
CREATE TABLE research_observation (
 observation_id TEXT PRIMARY KEY, environment TEXT NOT NULL, principal TEXT NOT NULL,
 project TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('usage','storage','dependency','pricing','billing')),
 observation_key TEXT NOT NULL, observed_at TIMESTAMPTZ NOT NULL,
 expires_at TIMESTAMPTZ NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX research_observation_scope ON research_observation(environment,project,principal,kind,observation_key,observed_at DESC);
REVOKE ALL ON research_identity,research_dataset_policy,research_dataset_grant,
 research_approval,research_governance_event,research_observation FROM PUBLIC;
ALTER TABLE research_identity ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_identity FORCE ROW LEVEL SECURITY;
CREATE POLICY self ON research_identity USING(login = session_user);
ALTER TABLE research_dataset_grant ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_dataset_grant FORCE ROW LEVEL SECURITY;
CREATE POLICY self ON research_dataset_grant USING(login = session_user);
ALTER TABLE research_dataset_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_dataset_policy FORCE ROW LEVEL SECURITY;
CREATE POLICY granted ON research_dataset_policy USING(EXISTS (
 SELECT 1 FROM research_identity i JOIN research_dataset_grant g ON g.login=i.login
 WHERE i.login=session_user AND i.enabled AND i.environment=research_dataset_policy.environment
 AND g.dataset=research_dataset_policy.dataset
));
ALTER TABLE research_approval ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_approval FORCE ROW LEVEL SECURITY;
CREATE POLICY self ON research_approval USING(login = session_user);
ALTER TABLE research_governance_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_governance_event FORCE ROW LEVEL SECURITY;
CREATE POLICY append_self ON research_governance_event FOR INSERT WITH CHECK(EXISTS (
 SELECT 1 FROM research_identity i WHERE i.login=session_user
 AND i.environment=research_governance_event.environment
 AND i.principal=research_governance_event.principal AND i.project=research_governance_event.project
));
CREATE POLICY audit_self ON research_governance_event FOR SELECT USING(EXISTS (
 SELECT 1 FROM research_identity i WHERE i.login=session_user AND i.enabled
 AND i.environment=research_governance_event.environment
 AND i.principal=research_governance_event.principal AND i.project=research_governance_event.project
));
-- The owner-defined view exposes safe aggregates, never raw audit rows. session_user
-- remains the authenticated LOGIN even though this view uses the owner's privileges.
CREATE VIEW research_quality_status WITH (security_barrier=true) AS
 SELECT e.dataset,COUNT(DISTINCT e.attempt_id) AS audited_attempts,
 COUNT(*) FILTER(WHERE e.event='failed' AND e.reason='quality') AS quality_failures,
 COUNT(*) FILTER(WHERE e.event='denied') AS denied_operations,
 MAX(e.recorded_at) FILTER(WHERE e.event='failed' AND e.reason='quality') AS last_quality_failure
 FROM research_governance_event e JOIN research_identity i
 ON i.login=session_user AND i.enabled AND i.environment=e.environment
 AND i.principal=e.principal AND i.project=e.project GROUP BY e.dataset;
ALTER TABLE research_observation ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_observation FORCE ROW LEVEL SECURITY;
CREATE POLICY view_scope ON research_observation FOR SELECT USING(EXISTS (
 SELECT 1 FROM research_identity i WHERE i.login=session_user AND i.enabled
 AND i.environment=research_observation.environment AND i.project=research_observation.project
 AND research_observation.principal IN (i.principal,'_platform')
));
CREATE POLICY append_observation ON research_observation FOR INSERT WITH CHECK(
 EXISTS (SELECT 1 FROM research_identity i
 WHERE i.login=session_user AND i.enabled AND i.environment=research_observation.environment
 AND i.project=research_observation.project AND (
 (research_observation.kind='usage' AND i.principal=research_observation.principal) OR
 (i.purpose='operations' AND research_observation.principal='_platform'
 AND research_observation.kind IN ('storage','dependency','pricing')) OR
 (i.purpose='operations' AND research_observation.principal<>'_platform'
 AND research_observation.kind='billing')))
);

-- The bootstrap owner/NOLOGIN owner group retains explicit maintenance access.
CREATE POLICY owner_maintenance ON research_identity TO CURRENT_USER USING (true) WITH CHECK (true);
CREATE POLICY owner_maintenance ON research_dataset_policy TO CURRENT_USER USING (true) WITH CHECK (true);
CREATE POLICY owner_maintenance ON research_dataset_grant TO CURRENT_USER USING (true) WITH CHECK (true);
CREATE POLICY owner_maintenance ON research_approval TO CURRENT_USER USING (true) WITH CHECK (true);
CREATE POLICY owner_maintenance ON research_governance_event TO CURRENT_USER USING (true) WITH CHECK (true);
CREATE POLICY owner_maintenance ON research_observation TO CURRENT_USER USING (true) WITH CHECK (true);
COMMIT;
-- For each distinct environment/user LOGIN, grant ONLY:
-- USAGE(public); SELECT(research_identity,research_dataset_policy,
-- research_dataset_grant,research_approval,research_observation);
-- SELECT(research_quality_status) gives only this LOGIN's safe audit aggregates.
-- INSERT(research_governance_event,research_observation).
-- No UPDATE, DELETE, TRUNCATE, owner, CREATE, BYPASSRLS or inherited elevated roles.
-- Source SELECT belongs to a separate, per-user database role named in source_logins.
-- Native source views/column grants must expose only that user's classified projection.
-- Owner-maintained storage/dependency observations and owner-approved approvals
-- are never writable by notebook users. Bootstrap/restore use an isolated owner path.
