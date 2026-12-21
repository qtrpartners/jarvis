-- Review against a dedicated analysis database; source owners execute this.
-- Use separately provisioned LOGIN identities and short-lived/secret credentials.
-- No commands here are applied automatically by Jarvis.
BEGIN;
CREATE ROLE jarvis_analysis_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE jarvis_analysis_auditor NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
GRANT USAGE ON SCHEMA approved_market TO jarvis_analysis_reader;
GRANT SELECT ON approved_market.ohlcv_hourly,
                approved_market.daily_pnl,
                approved_market.publications TO jarvis_analysis_reader;
-- Bootstrap the audit table with: python -m jobs.common.analysis init-audit
-- The example audit database uses public; keep CREATE revoked from runtime roles.
GRANT USAGE ON SCHEMA public TO jarvis_analysis_auditor;
GRANT INSERT ON public.analysis_query_event TO jarvis_analysis_auditor;
COMMIT;
-- Grant these groups to their own environment-specific LOGIN identities.
-- Do not grant pg_read_all_data, membership in owners/writers, CREATE, temporary
-- table privileges, data-modifying function EXECUTE, or BYPASSRLS. Audit defaults
-- and inherited/PUBLIC grants as well as explicit grants; use approved views/RLS.
-- Configure native database auditing of the LOGIN identities separately.
