-- Owner migration in the existing dedicated research-governance database.
-- No runtime DDL, elevated memberships, public grants or client-supplied identity.
BEGIN;
CREATE TABLE publication_policy (
 id TEXT PRIMARY KEY, environment TEXT NOT NULL, project TEXT NOT NULL,
 lifecycle TEXT NOT NULL CHECK(lifecycle IN ('scratch','active','published','regulated')),
 minimum_seconds BIGINT NOT NULL CHECK(minimum_seconds>=0),
 expiry_seconds BIGINT CHECK(expiry_seconds>=minimum_seconds),
 delete_enabled BOOLEAN NOT NULL DEFAULT FALSE, approved_by TEXT NOT NULL,
 download_roots TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE publication_capability (
 login TEXT NOT NULL REFERENCES research_identity(login),
 capability TEXT NOT NULL CHECK(capability IN ('review','operate','read_published')),
 PRIMARY KEY(login,capability)
);
CREATE TABLE publication_dataset (
 login TEXT NOT NULL REFERENCES research_identity(login), dataset TEXT NOT NULL,
 policy_revision TEXT NOT NULL, mapping_hash TEXT NOT NULL,
 allow_cache BOOLEAN NOT NULL DEFAULT FALSE, allow_report BOOLEAN NOT NULL DEFAULT FALSE,
 PRIMARY KEY(login,dataset)
);
CREATE TABLE publication_record (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),
 environment TEXT NOT NULL, project TEXT NOT NULL, login TEXT NOT NULL, principal TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('cache','draft','report','scratch')),
 policy_id TEXT NOT NULL REFERENCES publication_policy(id), lifecycle TEXT NOT NULL,
 sha256 TEXT NOT NULL CHECK(sha256~'^[0-9a-f]{64}$'),
 payload BYTEA CHECK(payload IS NULL OR (octet_length(payload)<=16000000
 AND encode(sha256(payload),'hex')=sha256)),
 metadata JSONB NOT NULL, inputs JSONB NOT NULL, logical_key TEXT,
 created_at TIMESTAMPTZ NOT NULL, retain_until TIMESTAMPTZ NOT NULL,
 expires_at TIMESTAMPTZ, purged_at TIMESTAMPTZ,
 CHECK((payload IS NULL)=(purged_at IS NOT NULL))
);
CREATE INDEX publication_cache_key ON publication_record(environment,project,login,logical_key,created_at DESC);
CREATE TABLE publication_reference (
 parent TEXT NOT NULL REFERENCES publication_record(id),
 child TEXT NOT NULL REFERENCES publication_record(id), PRIMARY KEY(parent,child), CHECK(parent<>child)
);
CREATE TABLE publication_review (
 id TEXT PRIMARY KEY, draft_id TEXT NOT NULL REFERENCES publication_record(id),
 reviewer_login TEXT NOT NULL, reviewer_principal TEXT NOT NULL,
 policy_id TEXT NOT NULL REFERENCES publication_policy(id),
 reserved_at TIMESTAMPTZ NOT NULL, expires_at TIMESTAMPTZ NOT NULL,
 payload BYTEA, sha256 TEXT, sealed_at TIMESTAMPTZ, revoked_at TIMESTAMPTZ,
 purged_at TIMESTAMPTZ,
 CHECK((sha256 IS NULL)=(sealed_at IS NULL)),
 CHECK((payload IS NULL)=(sealed_at IS NULL OR purged_at IS NOT NULL)),
 CHECK(payload IS NULL OR (octet_length(payload)<=16000000 AND encode(sha256(payload),'hex')=sha256))
);
CREATE TABLE publication_hold (
 record_id TEXT NOT NULL REFERENCES publication_record(id), ticket TEXT NOT NULL,
 placed_by TEXT NOT NULL, placed_at TIMESTAMPTZ NOT NULL,
 released_by TEXT, released_at TIMESTAMPTZ, PRIMARY KEY(record_id,ticket)
);
CREATE TABLE publication_recovery (
 record_id TEXT NOT NULL REFERENCES publication_record(id), sha256 TEXT NOT NULL,
 backup_sha256 TEXT NOT NULL, restored_digest TEXT NOT NULL, verified_at TIMESTAMPTZ NOT NULL,
 verified_by TEXT NOT NULL, review_hashes JSONB NOT NULL DEFAULT '{}',
 PRIMARY KEY(record_id,backup_sha256)
);
CREATE TABLE publication_event (
 id TEXT PRIMARY KEY, recorded_at TIMESTAMPTZ NOT NULL, environment TEXT NOT NULL,
 project TEXT NOT NULL, principal TEXT NOT NULL, operation TEXT NOT NULL,
 record_id TEXT, digest TEXT, detail TEXT NOT NULL
);

CREATE FUNCTION publication_actor() RETURNS research_identity LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity;
BEGIN
 IF current_setting('role')<>'none' THEN RAISE EXCEPTION 'publication role assumption denied'; END IF;
 SELECT * INTO a FROM public.research_identity WHERE login=session_user AND enabled FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'publication identity denied'; END IF;
 IF has_schema_privilege(session_user,'public','CREATE') OR EXISTS(SELECT 1 FROM pg_roles r
 WHERE (r.rolsuper OR r.rolbypassrls OR r.rolcreaterole OR r.rolcreatedb OR r.rolname IN
 ('pg_read_all_data','pg_write_all_data','pg_read_server_files','pg_write_server_files',
 'pg_execute_server_program','cloudsqlsuperuser','rds_superuser','azure_pg_admin'))
 AND pg_has_role(session_user,r.oid,'MEMBER')) THEN RAISE EXCEPTION 'publication privileged identity denied'; END IF;
 RETURN a;
END $$;
CREATE FUNCTION publication_has_capability(c TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.publication_capability g JOIN public.research_identity i
 ON i.login=g.login WHERE i.login=session_user AND i.enabled AND g.capability=c)
$$;
CREATE FUNCTION publication_inputs_allowed(subject TEXT, pins JSONB, mode TEXT) RETURNS BOOLEAN
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE pin JSONB; n INTEGER:=0;
BEGIN
 IF jsonb_typeof(pins)<>'array' OR jsonb_array_length(pins)>3662 THEN RETURN FALSE; END IF;
 FOR pin IN SELECT * FROM jsonb_array_elements(pins) LOOP
  n:=n+1;
  IF NOT EXISTS(SELECT 1 FROM public.research_identity i
    JOIN public.research_dataset_grant g ON g.login=i.login
    JOIN public.research_dataset_policy p ON p.environment=i.environment AND p.dataset=g.dataset
    JOIN public.publication_dataset d ON d.login=i.login AND d.dataset=p.dataset
    WHERE i.login=subject AND p.dataset=pin->>'dataset'
    AND p.mapping_hash=pin->>'mapping_hash' AND d.mapping_hash=p.mapping_hash
    AND d.policy_revision=p.revision AND p.classification<>'unknown'
    AND (p.classification<>'restricted' OR i.purpose='restricted')
    AND NOT EXISTS(SELECT 1 FROM jsonb_each_text(p.fields::jsonb) f
      WHERE f.value='unknown' OR (f.value='restricted' AND i.purpose<>'restricted'))
    AND NOT p.restrictions::jsonb ? 'no_export' AND g.operations::jsonb ? 'query'
    AND NOT EXISTS(SELECT 1 FROM jsonb_object_keys(p.fields::jsonb) k
      WHERE NOT g.columns_json::jsonb ? k)
    AND CASE WHEN mode='cache' THEN d.allow_cache ELSE d.allow_report END)
  THEN RETURN FALSE; END IF;
 END LOOP;
 RETURN n>=2;
END $$;
CREATE FUNCTION publication_readable(r public.publication_record) RETURNS BOOLEAN LANGUAGE sql STABLE
SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.research_identity i WHERE i.login=session_user AND i.enabled
 AND i.environment=r.environment AND i.project=r.project AND (
   (i.login=r.login AND (r.kind='scratch' OR public.publication_inputs_allowed(i.login,r.inputs,
      CASE WHEN r.kind='cache' THEN 'cache' ELSE 'report' END))
    AND (r.kind<>'cache' OR NOT EXISTS(SELECT 1 FROM jsonb_each_text(r.metadata->'identity'->'source_profile_hashes') h
      WHERE i.source_logins::jsonb->h.key->>'profile_hash' IS DISTINCT FROM h.value)))
   OR (r.kind='draft' AND public.publication_has_capability('review'))
   OR (r.kind='report' AND public.publication_has_capability('read_published'))
   OR public.publication_has_capability('operate')))
$$;
CREATE FUNCTION publication_log(op TEXT, rid TEXT, dg TEXT, note TEXT) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity;
BEGIN
 a:=public.publication_actor();
 INSERT INTO public.publication_event VALUES(replace(gen_random_uuid()::text,'-',''),clock_timestamp(),
 a.environment,a.project,a.principal,op,rid,dg,note);
END $$;

CREATE FUNCTION publication_put(k TEXT, pol TEXT, body BYTEA, producer TEXT, refs TEXT[] DEFAULT '{}')
RETURNS TEXT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; p public.publication_policy; data JSONB; pins JSONB;
 rid TEXT:=replace(gen_random_uuid()::text,'-',''); dg TEXT; lk TEXT; previous public.publication_record;
 result_hash TEXT; m JSONB;
BEGIN
 a:=public.publication_actor();
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||a.environment||'/'||a.project,0));
 IF k IN ('cache','draft') AND (producer IS NULL OR producer!~'^[0-9a-f]{32}$')
 THEN RAISE EXCEPTION 'publication producer run denied'; END IF;
 SELECT * INTO p FROM public.publication_policy WHERE id=pol AND environment=a.environment AND project=a.project FOR SHARE;
 IF NOT FOUND OR octet_length(body)>16000000 OR k NOT IN ('cache','draft','scratch')
 OR (k='scratch' AND p.lifecycle<>'scratch')
 OR (k='cache' AND p.lifecycle<>'active')
 OR (k='draft' AND p.lifecycle NOT IN ('scratch','active'))
 THEN RAISE EXCEPTION 'publication policy denied'; END IF;
 dg:=encode(sha256(body),'hex'); data:=convert_from(body,'UTF8')::jsonb;
 pins:=CASE WHEN k='cache' THEN data->'identity'->'inputs' WHEN k='draft' THEN data->'manifest'->'inputs' ELSE '[]'::jsonb END;
 IF k<>'scratch' THEN
  PERFORM 1 FROM public.research_dataset_policy WHERE environment=a.environment
   AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(pins) x) FOR SHARE;
  PERFORM 1 FROM public.research_dataset_grant WHERE login=a.login
   AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(pins) x) FOR SHARE;
  PERFORM 1 FROM public.publication_dataset WHERE login=a.login
   AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(pins) x) FOR SHARE;
 END IF;
 IF k<>'scratch' AND NOT public.publication_inputs_allowed(a.login,pins,CASE WHEN k='cache' THEN 'cache' ELSE 'report' END)
 THEN RAISE EXCEPTION 'publication source authorization denied'; END IF;
 IF k='cache' THEN
  lk:=data->>'key';
  IF lk IS NULL OR data->>'identity_canonical' IS NULL
   OR lk IS DISTINCT FROM encode(sha256(convert_to(data->>'identity_canonical','UTF8')),'hex')
   OR (data->>'identity_canonical')::jsonb IS DISTINCT FROM data->'identity'
   OR data->'identity'->>'actor' IS DISTINCT FROM a.principal OR data->'identity'->>'project' IS DISTINCT FROM a.project
   OR data->'identity'->>'environment' IS DISTINCT FROM a.environment
   OR jsonb_typeof(data->'metrics') IS DISTINCT FROM 'object'
   OR jsonb_typeof(data->'identity'->'source_profile_hashes') IS DISTINCT FROM 'object'
   OR NOT EXISTS(SELECT 1 FROM jsonb_each(data->'identity'->'source_profile_hashes'))
   OR (SELECT count(*) FROM jsonb_each(data->'metrics')) NOT BETWEEN 1 AND 100
   OR EXISTS(SELECT 1 FROM jsonb_each(data->'metrics') v WHERE jsonb_typeof(v.value)<>'number')
  THEN RAISE EXCEPTION 'publication cache contract denied'; END IF;
  result_hash:=encode(sha256(convert_to((data->'metrics')::text||coalesce((data->'temporal')::text,''),'UTF8')),'hex');
  PERFORM pg_advisory_xact_lock(hashtextextended(a.environment||'/'||a.project||'/'||a.login||'/'||lk,0));
  SELECT * INTO previous FROM public.publication_record WHERE environment=a.environment AND project=a.project
   AND login=a.login AND kind='cache' AND logical_key=lk ORDER BY created_at DESC,id LIMIT 1;
  IF FOUND AND previous.metadata->>'result_hash'<>result_hash THEN RAISE EXCEPTION 'publication deterministic cache conflict'; END IF;
  IF FOUND AND previous.payload IS NOT NULL AND (previous.expires_at IS NULL OR previous.expires_at>clock_timestamp()) THEN RETURN previous.id; END IF;
  m:=jsonb_build_object('result_hash',result_hash,'producer_run_id',producer,'identity',data->'identity');
 ELSIF k='draft' THEN
  IF data->'manifest'->'request'->>'actor' IS DISTINCT FROM a.principal OR data->'manifest'->'request'->>'project' IS DISTINCT FROM a.project
    OR data->'manifest'->'request'->>'environment' IS DISTINCT FROM a.environment THEN RAISE EXCEPTION 'publication draft scope denied'; END IF;
  m:=jsonb_build_object('manifest',data->'manifest','spec',data->'spec','renderer',data->'renderer');
 ELSE m:=jsonb_build_object('label',data->>'label'); END IF;
 IF cardinality(refs)>16 OR EXISTS(SELECT 1 FROM unnest(refs) x WHERE NOT EXISTS(
  SELECT 1 FROM public.publication_record r WHERE r.id=x AND r.login=a.login AND r.environment=a.environment
   AND r.project=a.project AND r.payload IS NOT NULL)) THEN RAISE EXCEPTION 'publication reference denied'; END IF;
 INSERT INTO public.publication_record VALUES(rid,a.environment,a.project,a.login,a.principal,k,p.id,p.lifecycle,dg,body,
 m,pins,lk,clock_timestamp(),clock_timestamp()+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE clock_timestamp()+p.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.publication_reference SELECT rid,x FROM unnest(refs) x;
 PERFORM public.publication_log('create',rid,dg,k); RETURN rid;
END $$;

CREATE FUNCTION publication_review_reserve(review_id TEXT, draft TEXT, pol TEXT, ttl INTEGER)
RETURNS public.publication_review LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; r public.publication_record; p public.publication_policy; v public.publication_review;
BEGIN
 a:=public.publication_actor();
 IF NOT public.publication_has_capability('review') OR ttl NOT BETWEEN 1 AND 86400 OR review_id!~'^[0-9a-f]{32}$'
 THEN RAISE EXCEPTION 'publication reviewer denied'; END IF;
 SELECT * INTO r FROM public.publication_record WHERE id=draft AND environment=a.environment AND project=a.project FOR SHARE;
 IF NOT FOUND OR r.kind<>'draft' OR r.payload IS NULL OR r.login=a.login OR r.principal=a.principal
 OR (r.expires_at IS NOT NULL AND r.expires_at<=clock_timestamp()) THEN RAISE EXCEPTION 'publication independent review denied'; END IF;
 SELECT * INTO p FROM public.publication_policy WHERE id=pol AND environment=a.environment AND project=a.project FOR SHARE;
 IF NOT FOUND OR p.lifecycle NOT IN ('published','regulated') THEN RAISE EXCEPTION 'publication review policy denied'; END IF;
 INSERT INTO public.publication_review VALUES(review_id,draft,a.login,a.principal,p.id,clock_timestamp(),
 clock_timestamp()+ttl*interval '1 second',NULL,NULL,NULL,NULL,NULL) RETURNING * INTO v;
 PERFORM public.publication_log('review_reserved',draft,r.sha256,review_id); RETURN v;
END $$;
CREATE FUNCTION publication_review_seal(review_id TEXT, body BYTEA) RETURNS TEXT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; v public.publication_review; r public.publication_record; data JSONB; dg TEXT;
BEGIN
 a:=public.publication_actor();
 SELECT * INTO v FROM public.publication_review WHERE id=review_id AND reviewer_login=a.login FOR UPDATE;
 IF NOT FOUND OR NOT public.publication_has_capability('review') OR v.expires_at<=clock_timestamp()
 OR v.revoked_at IS NOT NULL
 OR v.purged_at IS NOT NULL
 OR octet_length(body)>16000000 THEN RAISE EXCEPTION 'publication review sealing denied'; END IF;
 dg:=encode(sha256(body),'hex');
 IF v.payload IS NOT NULL THEN
  IF v.sha256=dg THEN RETURN dg; END IF; RAISE EXCEPTION 'publication approval is immutable';
 END IF;
 SELECT * INTO r FROM public.publication_record WHERE id=v.draft_id AND payload IS NOT NULL FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'publication draft unavailable'; END IF;
 data:=convert_from(body,'UTF8')::jsonb;
 IF data->>'schema_version' IS DISTINCT FROM '1'
 OR data->'draft' IS DISTINCT FROM convert_from(r.payload,'UTF8')::jsonb OR data->'publication'->>'review_id' IS DISTINCT FROM v.id
 OR data->'publication'->>'draft_sha256' IS DISTINCT FROM r.sha256 OR data->'publication'->>'reviewer_login' IS DISTINCT FROM a.login
 OR data->'publication'->>'reviewer' IS DISTINCT FROM a.principal
 OR (data->'publication'->>'reviewed_at')::timestamptz IS DISTINCT FROM v.reserved_at
 THEN RAISE EXCEPTION 'publication approval content mismatch'; END IF;
 UPDATE public.publication_review SET payload=body,sha256=dg,sealed_at=clock_timestamp() WHERE id=v.id;
 PERFORM public.publication_log('review_sealed',r.id,dg,v.id); RETURN dg;
END $$;
CREATE FUNCTION publication_publish(review_id TEXT) RETURNS TEXT LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; v public.publication_review; d public.publication_record;
 p public.publication_policy; rid TEXT:=replace(gen_random_uuid()::text,'-',''); existing TEXT;
BEGIN
 a:=public.publication_actor();
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||a.environment||'/'||a.project,0));
 SELECT * INTO v FROM public.publication_review WHERE id=review_id FOR UPDATE;
 IF NOT FOUND OR v.payload IS NULL OR v.expires_at<=clock_timestamp() OR v.revoked_at IS NOT NULL
 THEN RAISE EXCEPTION 'publication approval unavailable'; END IF;
 PERFORM 1 FROM public.research_identity WHERE login=v.reviewer_login FOR SHARE;
 PERFORM 1 FROM public.publication_capability WHERE login=v.reviewer_login AND capability='review' FOR SHARE;
 SELECT * INTO d FROM public.publication_record WHERE id=v.draft_id AND login=a.login AND environment=a.environment AND project=a.project FOR SHARE;
 PERFORM 1 FROM public.research_dataset_policy WHERE environment=a.environment
  AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(d.inputs) x) FOR SHARE;
 PERFORM 1 FROM public.research_dataset_grant WHERE login=a.login
  AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(d.inputs) x) FOR SHARE;
 PERFORM 1 FROM public.publication_dataset WHERE login=a.login
  AND dataset IN (SELECT x->>'dataset' FROM jsonb_array_elements(d.inputs) x) FOR SHARE;
 IF d.id IS NULL OR d.payload IS NULL OR (d.expires_at IS NOT NULL AND d.expires_at<=clock_timestamp())
 OR NOT public.publication_inputs_allowed(a.login,d.inputs,'report')
 OR NOT EXISTS(SELECT 1 FROM public.research_identity i JOIN public.publication_capability c ON c.login=i.login
 WHERE i.login=v.reviewer_login AND i.enabled AND i.environment=a.environment AND i.project=a.project AND c.capability='review')
 THEN RAISE EXCEPTION 'publication final authorization denied'; END IF;
 SELECT * INTO p FROM public.publication_policy WHERE id=v.policy_id AND environment=a.environment AND project=a.project FOR SHARE;
 IF NOT FOUND OR p.lifecycle NOT IN ('published','regulated') THEN RAISE EXCEPTION 'publication policy unavailable'; END IF;
 SELECT id INTO existing FROM public.publication_record WHERE login=a.login AND environment=a.environment
 AND project=a.project AND kind='report' AND metadata->>'review_id'=v.id;
 IF FOUND THEN RETURN existing; END IF;
 INSERT INTO public.publication_record VALUES(rid,a.environment,a.project,a.login,a.principal,'report',p.id,p.lifecycle,
 v.sha256,v.payload,d.metadata||jsonb_build_object('review_id',v.id,'reviewer',v.reviewer_principal,
 'reviewed_at',v.reserved_at,'bundle_sha256',v.sha256),d.inputs,NULL,clock_timestamp(),
 clock_timestamp()+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE clock_timestamp()+p.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.publication_reference SELECT rid,child FROM public.publication_reference WHERE parent=d.id;
 PERFORM public.publication_log('publish',rid,v.sha256,v.id); RETURN rid;
END $$;

CREATE FUNCTION publication_review_revoke(review_id TEXT) RETURNS VOID LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; v public.publication_review;
BEGIN
 a:=public.publication_actor();
 SELECT v0.* INTO v FROM public.publication_review v0 JOIN public.publication_record d ON d.id=v0.draft_id
 WHERE v0.id=review_id AND d.environment=a.environment AND d.project=a.project FOR UPDATE OF v0;
 IF NOT FOUND OR NOT ((v.reviewer_login=a.login AND public.publication_has_capability('review'))
 OR public.publication_has_capability('operate')) THEN RAISE EXCEPTION 'publication review revocation denied'; END IF;
 UPDATE public.publication_review SET revoked_at=coalesce(revoked_at,clock_timestamp()) WHERE id=v.id;
 PERFORM public.publication_log('review_revoked',v.draft_id,v.sha256,v.id);
END $$;

CREATE FUNCTION publication_set_hold(rid TEXT, ticket TEXT, release BOOLEAN DEFAULT FALSE) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity;
BEGIN
 a:=public.publication_actor();
 IF NOT public.publication_has_capability('operate') OR ticket!~'^[a-z][a-z0-9_]{0,62}$'
 OR NOT EXISTS(SELECT 1 FROM public.publication_record WHERE id=rid AND environment=a.environment AND project=a.project)
 THEN RAISE EXCEPTION 'publication hold denied'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||a.environment||'/'||a.project,0));
 IF release THEN
  UPDATE public.publication_hold SET released_by=a.login,released_at=clock_timestamp()
   WHERE record_id=rid AND publication_hold.ticket=publication_set_hold.ticket AND released_at IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'publication hold absent or already released'; END IF;
 ELSE
  INSERT INTO public.publication_hold VALUES(rid,ticket,a.login,clock_timestamp(),NULL,NULL);
 END IF;
 PERFORM public.publication_log(CASE WHEN release THEN 'hold_released' ELSE 'hold_placed' END,rid,NULL,ticket);
END $$;
CREATE FUNCTION publication_purge(rid TEXT, dry_run BOOLEAN DEFAULT TRUE) RETURNS TEXT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.research_identity; r public.publication_record; p public.publication_policy;
BEGIN
 a:=public.publication_actor();
 IF NOT public.publication_has_capability('operate') THEN RAISE EXCEPTION 'publication operator denied'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||a.environment||'/'||a.project,0));
 SELECT * INTO r FROM public.publication_record WHERE id=rid AND environment=a.environment AND project=a.project FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'publication record unavailable'; END IF;
 SELECT * INTO p FROM public.publication_policy WHERE id=r.policy_id FOR SHARE;
 IF r.payload IS NULL THEN RETURN 'already_purged'; END IF;
 IF NOT p.delete_enabled OR r.expires_at IS NULL OR r.expires_at>clock_timestamp()
 OR r.retain_until>clock_timestamp() THEN RETURN 'retained_by_policy'; END IF;
 IF EXISTS(WITH RECURSIVE parents(id) AS (SELECT rid UNION SELECT f.parent FROM public.publication_reference f JOIN parents x ON f.child=x.id)
 SELECT 1 FROM parents x JOIN public.publication_hold h ON h.record_id=x.id WHERE h.released_at IS NULL)
 THEN RETURN 'legal_hold'; END IF;
 IF EXISTS(SELECT 1 FROM public.publication_reference f JOIN public.publication_record parent ON parent.id=f.parent
 WHERE f.child=rid AND parent.payload IS NOT NULL) THEN RETURN 'referenced'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.publication_recovery recovery
 WHERE recovery.record_id=rid AND recovery.sha256=r.sha256
 AND NOT EXISTS(SELECT 1 FROM public.publication_review v
 WHERE v.payload IS NOT NULL AND (v.draft_id=rid OR v.id=r.metadata->>'review_id')
 AND NOT EXISTS(SELECT 1 FROM public.publication_record d
   WHERE d.id=v.draft_id AND d.id<>rid AND d.payload IS NOT NULL)
 AND NOT EXISTS(SELECT 1 FROM public.publication_record pub WHERE pub.kind='report'
   AND pub.id<>rid AND pub.metadata->>'review_id'=v.id AND pub.payload IS NOT NULL)
 AND recovery.review_hashes->>v.id IS DISTINCT FROM v.sha256))
 THEN RETURN 'recovery_unverified'; END IF;
 IF dry_run THEN RETURN 'eligible'; END IF;
 UPDATE public.publication_record SET payload=NULL,purged_at=clock_timestamp(),
 metadata=(metadata-'manifest'-'spec'-'identity')||jsonb_build_object(
   'identity',jsonb_build_object('source_profile_hashes',metadata#>'{identity,source_profile_hashes}'),
   'run_provenance',jsonb_build_object(
     'run_id',metadata#>'{manifest,request,run_id}',
     'code_commit',metadata#>'{manifest,request,code_commit}',
     'code_tree_hash',metadata#>'{manifest,request,code_tree_hash}',
     'dependency_lock_hash',metadata#>'{manifest,request,dependency_lock_hash}',
     'image_digest',metadata#>'{manifest,request,image_digest}',
     'runtime_hash',metadata#>'{manifest,runtime_hash}'))
 WHERE id=rid;
 -- Review bytes inherit the retained draft/report closure. Keep approval identity
 -- and digests, but do not leave an ungoverned duplicate after its closure expires.
 UPDATE public.publication_review v SET payload=NULL,purged_at=clock_timestamp()
 WHERE v.payload IS NOT NULL AND (v.draft_id=rid OR v.id=r.metadata->>'review_id')
 AND NOT EXISTS(SELECT 1 FROM public.publication_record d WHERE d.id=v.draft_id AND d.payload IS NOT NULL)
 AND NOT EXISTS(SELECT 1 FROM public.publication_record pub WHERE pub.kind='report'
   AND pub.metadata->>'review_id'=v.id AND pub.payload IS NOT NULL);
 PERFORM public.publication_log('purge',rid,r.sha256,'verified_recovery'); RETURN 'purged';
END $$;

-- No runtime table mutation. All mutation goes through scoped server functions.
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['publication_policy','publication_capability','publication_dataset','publication_record',
 'publication_reference','publication_review','publication_hold','publication_recovery','publication_event'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;
CREATE POLICY scoped ON publication_policy FOR SELECT USING(EXISTS(SELECT 1 FROM research_identity i WHERE i.login=session_user AND i.enabled AND i.environment=publication_policy.environment AND i.project=publication_policy.project));
CREATE POLICY scoped ON publication_capability FOR SELECT USING(login=session_user);
CREATE POLICY scoped ON publication_dataset FOR SELECT USING(login=session_user);
CREATE POLICY scoped ON publication_record FOR SELECT USING(publication_readable(publication_record));
CREATE POLICY scoped ON publication_reference FOR SELECT USING(EXISTS(SELECT 1 FROM publication_record r WHERE r.id=parent));
CREATE POLICY scoped ON publication_review FOR SELECT USING(EXISTS(SELECT 1 FROM publication_record r WHERE r.id=draft_id));
CREATE POLICY scoped ON publication_hold FOR SELECT USING(EXISTS(SELECT 1 FROM publication_record r WHERE r.id=record_id));
CREATE POLICY scoped ON publication_recovery FOR SELECT USING(EXISTS(SELECT 1 FROM publication_record r WHERE r.id=record_id));
CREATE POLICY scoped ON publication_event FOR SELECT USING(EXISTS(SELECT 1 FROM research_identity i WHERE i.login=session_user AND i.enabled AND i.environment=publication_event.environment AND i.project=publication_event.project AND (i.principal=publication_event.principal OR publication_has_capability('operate'))));
DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND starts_with(proname,'publication_') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
