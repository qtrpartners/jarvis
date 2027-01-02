-- Additive owner-only migration after publication-schema.sql, in one transaction.
ALTER TABLE public.publication_record DROP CONSTRAINT publication_record_kind_check;
ALTER TABLE public.publication_record ADD CONSTRAINT publication_record_kind_check
 CHECK(kind IN ('cache','draft','report','scratch','run','study','agent'));
CREATE UNIQUE INDEX publication_completed_run_identity
 ON public.publication_record(environment,project,login,logical_key) WHERE kind='run';

CREATE FUNCTION publication_run_put(pol TEXT, body BYTEA)
RETURNS TEXT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; p public.publication_policy; data JSONB; pins JSONB;
 rid TEXT:=replace(gen_random_uuid()::text,'-',''); dg TEXT; producer TEXT;
 previous public.publication_record; started TIMESTAMPTZ; completed TIMESTAMPTZ;
BEGIN
 a:=public.publication_actor();
 IF a.purpose='operations' OR body IS NULL OR octet_length(body) NOT BETWEEN 1 AND 4000000
 THEN RAISE EXCEPTION 'completed run identity or payload denied'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||a.environment||'/'||a.project,0));
 SELECT * INTO p FROM public.publication_policy
 WHERE id=pol AND environment=a.environment AND project=a.project AND lifecycle='active' FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'completed run retention denied'; END IF;
 data:=convert_from(body,'UTF8')::jsonb; producer:=data->'request'->>'run_id';
 pins:=data->'inputs';
 IF jsonb_typeof(data) IS DISTINCT FROM 'object' OR data->>'schema_version' IS DISTINCT FROM '1'
 OR producer IS NULL OR producer!~'^[0-9a-f]{32}$'
 OR data->'request'->>'actor' IS DISTINCT FROM a.principal
 OR data->'request'->>'environment' IS DISTINCT FROM a.environment
 OR data->'request'->>'project' IS DISTINCT FROM a.project
 OR jsonb_typeof(pins) IS DISTINCT FROM 'array'
 OR pins IS DISTINCT FROM data->'request'->'inputs'
 OR jsonb_typeof(data->'code') IS DISTINCT FROM 'object'
 OR data->'code'->>'project' IS DISTINCT FROM a.project
 OR data->'code'->>'code_commit' IS NULL
 OR data->'code'->>'code_commit' !~ '^([0-9a-f]{40}|[0-9a-f]{64})$'
 OR data->'code'->>'code_tree_hash' IS NULL
 OR data->'code'->>'code_tree_hash' !~ '^[0-9a-f]{64}$'
 OR data->'code'->>'code_commit' IS DISTINCT FROM data->'request'->>'code_commit'
 OR data->'code'->>'code_tree_hash' IS DISTINCT FROM data->'request'->>'code_tree_hash'
 OR data->'code'->>'entrypoint' IS DISTINCT FROM data->'request'->>'entrypoint'
 OR data->'code'->>'dependency_lock_hash' IS DISTINCT FROM data->'request'->>'dependency_lock_hash'
 OR jsonb_typeof(data->'runtime') IS DISTINCT FROM 'object'
 OR data->>'runtime_hash' IS NULL OR data->>'runtime_hash' !~ '^[0-9a-f]{64}$'
 OR jsonb_typeof(data->'metrics') IS DISTINCT FROM 'object'
 OR jsonb_typeof(data->'outputs') IS DISTINCT FROM 'array'
 THEN RAISE EXCEPTION 'completed run manifest denied'; END IF;
 IF jsonb_array_length(data->'outputs') NOT BETWEEN 1 AND 1000
 OR EXISTS(SELECT 1 FROM jsonb_array_elements(data->'outputs') o
 WHERE o->>'sha256' IS NULL OR o->>'sha256' !~ '^[0-9a-f]{64}$'
 OR jsonb_typeof(o->'bytes') IS DISTINCT FROM 'number'
 OR o->>'bytes' !~ '^[1-9][0-9]{0,18}$'
 OR jsonb_typeof(o->'uri') IS DISTINCT FROM 'string'
 OR length(o->>'uri') NOT BETWEEN 1 AND 2048)
 OR data->>'started_at' IS NULL OR data->>'completed_at' IS NULL
 OR data->>'started_at' !~ '(Z|[+-][0-9]{2}:[0-9]{2})$'
 OR data->>'completed_at' !~ '(Z|[+-][0-9]{2}:[0-9]{2})$'
 THEN RAISE EXCEPTION 'completed run outputs or timestamps denied'; END IF;
 started:=(data->>'started_at')::timestamptz; completed:=(data->>'completed_at')::timestamptz;
 IF NOT isfinite(started) OR NOT isfinite(completed) OR completed<started
 OR completed>clock_timestamp()+interval '1 second'
 THEN RAISE EXCEPTION 'completed run timestamp order denied'; END IF;
 PERFORM 1 FROM public.research_dataset_policy WHERE environment=a.environment
 AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(pins) x) FOR SHARE;
 PERFORM 1 FROM public.research_dataset_grant WHERE login=a.login
 AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(pins) x) FOR SHARE;
 PERFORM 1 FROM public.publication_dataset WHERE login=a.login
 AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(pins) x) FOR SHARE;
 IF NOT public.publication_inputs_allowed(a.login,pins,'report')
 THEN RAISE EXCEPTION 'completed run source disclosure denied'; END IF;
 dg:=encode(sha256(body),'hex');
 PERFORM pg_advisory_xact_lock(hashtextextended('completed_run/'||a.environment||'/'||a.project||'/'||a.login||'/'||producer,0));
 SELECT * INTO previous FROM public.publication_record WHERE environment=a.environment
 AND project=a.project AND login=a.login AND kind='run' AND logical_key=producer;
 IF FOUND THEN
  IF previous.sha256<>dg OR previous.policy_id<>pol OR previous.payload IS NULL
  OR (previous.expires_at IS NOT NULL AND previous.expires_at<=clock_timestamp())
  THEN RAISE EXCEPTION 'completed run immutable conflict or unavailable'; END IF;
  RETURN previous.id;
 END IF;
 INSERT INTO public.publication_record VALUES(rid,a.environment,a.project,a.login,a.principal,
 'run',p.id,p.lifecycle,dg,body,jsonb_build_object('manifest',data),pins,producer,
 clock_timestamp(),clock_timestamp()+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE clock_timestamp()+p.expiry_seconds*interval '1 second' END,NULL);
 PERFORM public.publication_log('create',rid,dg,'completed_run');
 RETURN rid;
END $$;
REVOKE ALL ON FUNCTION public.publication_run_put(TEXT,BYTEA) FROM PUBLIC;
