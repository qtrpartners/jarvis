-- Owner-only additive migration after projects/schema.sql and publication bootstrap.
BEGIN;
ALTER TABLE publication_record DROP CONSTRAINT publication_record_kind_check;
ALTER TABLE publication_record ADD CONSTRAINT publication_record_kind_check
 CHECK(kind IN ('cache','draft','report','scratch','run','study','agent'));
CREATE TABLE study_control (
 hub TEXT NOT NULL, project TEXT NOT NULL, epoch TEXT NOT NULL CHECK(epoch~'^[0-9a-f]{32}$'),
 enabled BOOLEAN NOT NULL DEFAULT TRUE, PRIMARY KEY(hub,project),
 FOREIGN KEY(hub,project) REFERENCES team_project(hub,id)
);
CREATE TABLE study_template (
 hub TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL,
 revision BIGINT NOT NULL CHECK(revision BETWEEN 1 AND 9007199254740991),
 enabled BOOLEAN NOT NULL DEFAULT TRUE, PRIMARY KEY(hub,project,id),
 FOREIGN KEY(hub,project) REFERENCES study_control(hub,project)
);
CREATE TABLE study_template_revision (
 hub TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL, revision BIGINT NOT NULL,
 sha256 TEXT NOT NULL, body BYTEA NOT NULL CHECK(octet_length(body)<=32000
 AND encode(sha256(body),'hex')=sha256),
 PRIMARY KEY(hub,project,id,revision),
 FOREIGN KEY(hub,project,id) REFERENCES study_template(hub,project,id)
);
CREATE TABLE study_policy (
 hub TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL, sha256 TEXT NOT NULL,
 body JSONB NOT NULL CHECK(octet_length(body::text)<=12000
 AND body->>'id'=id AND body->>'hub'=hub AND body->>'project'=project
 AND body->>'classification' IN ('internal','restricted')),
 enabled BOOLEAN NOT NULL DEFAULT TRUE, PRIMARY KEY(hub,project,id),
 FOREIGN KEY(hub,project) REFERENCES study_control(hub,project)
);
CREATE TABLE study_record (
 hub TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL CHECK(id~'^[0-9a-f]{32}$'),
 owner TEXT NOT NULL REFERENCES workspace_user(username), policy_id TEXT NOT NULL,
 revision BIGINT NOT NULL CHECK(revision BETWEEN 0 AND 9007199254740990),
 acl_version BIGINT NOT NULL CHECK(acl_version BETWEEN 1 AND 9007199254740991),
 visibility TEXT NOT NULL CHECK(visibility IN ('private','project')),
 PRIMARY KEY(hub,project,id),
 FOREIGN KEY(hub,project,policy_id) REFERENCES study_policy(hub,project,id)
);
CREATE TABLE study_grant (
 hub TEXT NOT NULL, project TEXT NOT NULL, record TEXT NOT NULL,
 username TEXT NOT NULL REFERENCES workspace_user(username),
 mode TEXT NOT NULL CHECK(mode IN ('view','edit')), PRIMARY KEY(hub,project,record,username),
 FOREIGN KEY(hub,project,record) REFERENCES study_record(hub,project,id)
);
CREATE TABLE study_revision (
 hub TEXT NOT NULL, project TEXT NOT NULL, record TEXT NOT NULL, revision BIGINT NOT NULL,
 publication_id TEXT NOT NULL UNIQUE REFERENCES publication_record(id), sha256 TEXT NOT NULL,
 author TEXT NOT NULL REFERENCES workspace_user(username), created_at TIMESTAMPTZ NOT NULL,
 template_id TEXT NOT NULL, template_revision BIGINT NOT NULL, status TEXT,
 PRIMARY KEY(hub,project,record,revision),
 FOREIGN KEY(hub,project,record) REFERENCES study_record(hub,project,id),
 FOREIGN KEY(hub,project,template_id,template_revision)
 REFERENCES study_template_revision(hub,project,id,revision)
);
CREATE TABLE study_operation (
 hub TEXT NOT NULL, project TEXT NOT NULL, record TEXT NOT NULL,
 id TEXT NOT NULL CHECK(id~'^[0-9a-f]{32}$'), actor TEXT NOT NULL,
 action TEXT NOT NULL CHECK(action IN ('save','grant','visibility')),
 request_sha256 TEXT NOT NULL, result JSONB NOT NULL CHECK(octet_length(result::text)<=2000),
 created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(hub,project,record,id),
 FOREIGN KEY(hub,project,record) REFERENCES study_record(hub,project,id)
);
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['study_control','study_template','study_template_revision',
 'study_policy','study_record','study_grant','study_revision','study_operation'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;

CREATE FUNCTION study_allowed(h TEXT,a TEXT,p TEXT,rid TEXT,editing BOOLEAN DEFAULT FALSE)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.workspace_controlled(h) AND public.team_project_allowed(h,a,p)
 AND EXISTS(SELECT 1 FROM public.study_control c JOIN public.study_record r
 ON r.hub=c.hub AND r.project=c.project JOIN public.study_policy s
 ON s.hub=r.hub AND s.project=r.project AND s.id=r.policy_id
 JOIN public.workspace_user u ON u.username=a AND u.hub=h
 JOIN public.research_identity i ON i.login=u.research_login AND i.enabled
 WHERE c.hub=h AND c.project=p AND c.enabled AND s.enabled AND r.id=rid
 AND (s.body->>'classification'='internal' OR i.purpose='restricted')
 AND (r.owner=a OR (NOT editing AND r.visibility='project') OR EXISTS(
 SELECT 1 FROM public.study_grant g WHERE g.hub=h AND g.project=p AND g.record=rid
 AND g.username=a AND (NOT editing OR g.mode='edit'))))
$$;
CREATE FUNCTION study_head(h TEXT,a TEXT,p TEXT,rid TEXT) RETURNS JSONB
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT jsonb_build_object('id',r.id,'owner',r.owner,'policy',r.policy_id,'revision',r.revision,'sha256',v.sha256,
 'etag',encode(sha256(convert_to(c.epoch||'/'||r.id||'/'||r.revision||'/'||v.sha256||'/'||r.acl_version,'UTF8')),'hex'),
 'visibility',r.visibility,'can_edit',public.study_allowed(h,a,p,rid,TRUE),
 'can_share',r.owner=a,'created_at',v.created_at,'author',v.author)
 FROM public.study_record r JOIN public.study_control c ON c.hub=r.hub AND c.project=r.project
 JOIN public.study_revision v ON v.hub=r.hub AND v.project=r.project AND v.record=r.id AND v.revision=r.revision
 WHERE r.hub=h AND r.project=p AND r.id=rid AND public.study_allowed(h,a,p,rid,FALSE)
$$;
CREATE FUNCTION study_options(h TEXT,a TEXT,p TEXT) RETURNS JSONB
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT jsonb_build_object(
 'policies',coalesce((SELECT jsonb_agg(jsonb_build_object('definition',s.body,'sha256',s.sha256)
 ORDER BY s.id) FROM public.study_policy s
 WHERE s.hub=h AND s.project=p AND s.enabled
 AND (s.body->>'classification'='internal' OR EXISTS(SELECT 1 FROM public.workspace_user u
 JOIN public.research_identity i ON i.login=u.research_login AND i.enabled
 WHERE u.hub=h AND u.username=a AND i.purpose='restricted'))),'[]'::jsonb),
 'templates',coalesce((SELECT jsonb_agg(jsonb_build_object(
 'pin',jsonb_build_object('id',t.id,'revision',t.revision,'sha256',v.sha256),
 'definition',convert_from(v.body,'UTF8')::jsonb,'enabled',t.enabled) ORDER BY t.id)
 FROM public.study_template t JOIN public.study_template_revision v
 ON v.hub=t.hub AND v.project=t.project AND v.id=t.id AND v.revision=t.revision
 WHERE t.hub=h AND t.project=p AND t.enabled
 AND EXISTS(SELECT 1 FROM public.study_policy s WHERE s.hub=h AND s.project=p
 AND s.enabled AND s.body->'templates' ? t.id AND
 (s.body->>'classification'='internal' OR EXISTS(SELECT 1 FROM public.workspace_user u
 JOIN public.research_identity i ON i.login=u.research_login AND i.enabled
 WHERE u.hub=h AND u.username=a AND i.purpose='restricted')))),'[]'::jsonb))
 WHERE public.workspace_controlled(h) AND public.team_project_allowed(h,a,p)
 AND EXISTS(SELECT 1 FROM public.study_control WHERE hub=h AND project=p AND enabled)
$$;
CREATE FUNCTION study_template_get(h TEXT,a TEXT,p TEXT,tid TEXT,ver BIGINT) RETURNS BYTEA
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT t.body FROM public.study_template_revision t WHERE t.hub=h AND t.project=p
 AND t.id=tid AND t.revision=ver AND public.workspace_controlled(h)
 AND public.team_project_allowed(h,a,p)
 AND EXISTS(SELECT 1 FROM public.study_policy s WHERE s.hub=h AND s.project=p
 AND s.enabled AND s.body->'templates' ? tid AND
 (s.body->>'classification'='internal' OR EXISTS(SELECT 1 FROM public.workspace_user u
 JOIN public.research_identity i ON i.login=u.research_login AND i.enabled
 WHERE u.hub=h AND u.username=a AND i.purpose='restricted')))
$$;
CREATE FUNCTION study_read(h TEXT,a TEXT,p TEXT,rid TEXT,ver BIGINT DEFAULT NULL,dg TEXT DEFAULT NULL)
RETURNS TABLE(head JSONB,payload BYTEA,sha256 TEXT,revision BIGINT,created_at TIMESTAMPTZ,author TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.study_head(h,a,p,rid),
 CASE WHEN pr.expires_at IS NULL OR pr.expires_at>clock_timestamp() THEN pr.payload ELSE NULL END,
 v.sha256,v.revision,v.created_at,v.author FROM public.study_revision v
 JOIN public.study_record r ON r.hub=v.hub AND r.project=v.project AND r.id=v.record
 JOIN public.publication_record pr ON pr.id=v.publication_id AND pr.kind='study' AND pr.sha256=v.sha256
 WHERE v.hub=h AND v.project=p AND v.record=rid
 AND v.revision=coalesce(ver,CASE WHEN dg IS NULL THEN r.revision ELSE v.revision END)
 AND (dg IS NULL OR v.sha256=dg) AND public.study_allowed(h,a,p,rid,FALSE)
 ORDER BY v.revision DESC LIMIT 1
$$;
CREATE FUNCTION study_list(h TEXT,a TEXT,p TEXT,needle TEXT) RETURNS TABLE(id TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT r.id FROM public.study_record r JOIN public.study_revision v
 ON v.hub=r.hub AND v.project=r.project AND v.record=r.id AND v.revision=r.revision
 JOIN public.publication_record pr ON pr.id=v.publication_id
 WHERE r.hub=h AND r.project=p AND public.study_allowed(h,a,p,r.id,FALSE)
 AND (needle='' OR (pr.payload IS NOT NULL AND (pr.expires_at IS NULL OR pr.expires_at>clock_timestamp())
 AND strpos(lower(coalesce(convert_from(pr.payload,'UTF8')::jsonb#>>'{content,title}','')||' '||
 coalesce(convert_from(pr.payload,'UTF8')::jsonb#>>'{content,question}','')),lower(needle))>0))
 ORDER BY v.created_at DESC,r.id LIMIT 101
$$;
CREATE FUNCTION study_history(h TEXT,a TEXT,p TEXT,rid TEXT,before_ver BIGINT,lim INTEGER)
RETURNS TABLE(revision BIGINT,sha256 TEXT,author TEXT,created_at TIMESTAMPTZ)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT v.revision,v.sha256,v.author,v.created_at FROM public.study_revision v
 WHERE v.hub=h AND v.project=p AND v.record=rid AND public.study_allowed(h,a,p,rid,FALSE)
 AND (before_ver IS NULL OR v.revision<before_ver)
 ORDER BY v.revision DESC LIMIT least(greatest(lim,1),51)
$$;
CREATE FUNCTION study_sharing(h TEXT,a TEXT,p TEXT,rid TEXT) RETURNS TABLE(username TEXT,mode TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT g.username,g.mode FROM public.study_grant g JOIN public.study_record r
 ON r.hub=g.hub AND r.project=g.project AND r.id=g.record
 WHERE r.hub=h AND r.project=p AND r.id=rid AND r.owner=a
 AND public.study_allowed(h,a,p,rid,FALSE) ORDER BY g.username LIMIT 101
$$;

CREATE FUNCTION study_write(h TEXT,a TEXT,p TEXT,rid TEXT,expected BIGINT,observed TEXT,raw BYTEA)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE d JSONB; contents JSONB; pol public.study_policy; retain public.publication_policy;
 r public.study_record; t public.study_template_revision; schema JSONB; previous_status TEXT;
 operation TEXT; dg TEXT; req TEXT; prior public.study_operation; receipt JSONB; head JSONB;
 pub TEXT:=replace(gen_random_uuid()::text,'-',''); moment TIMESTAMPTZ:=clock_timestamp();
 research_login TEXT; principal TEXT; env TEXT; pin JSONB; ref JSONB; key TEXT;
BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.team_project_allowed(h,a,p)
 THEN RAISE EXCEPTION 'study unavailable' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.team_project WHERE hub=h AND id=p FOR SHARE;
 SELECT c.environment INTO env FROM public.workspace_controller c WHERE c.hub=h AND c.project=p;
 IF env='prod' THEN RAISE EXCEPTION 'study read only' USING ERRCODE='42501'; END IF;
 SELECT u.research_login,i.principal INTO research_login,principal FROM public.workspace_user u
 JOIN public.research_identity i ON i.login=u.research_login AND i.enabled
 WHERE u.hub=h AND u.username=a FOR SHARE OF u,i;
 IF NOT FOUND OR NOT public.team_project_allowed(h,a,p) THEN
 RAISE EXCEPTION 'study unavailable' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.study_control WHERE hub=h AND project=p AND enabled FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'study authority unavailable'; END IF;
 IF raw IS NULL OR octet_length(raw) NOT BETWEEN 1 AND 128000 OR rid!~'^[0-9a-f]{32}$'
 OR expected NOT BETWEEN 0 AND 9007199254740989 THEN
 RAISE EXCEPTION 'study request invalid' USING ERRCODE='22023'; END IF;
 d:=convert_from(raw,'UTF8')::jsonb; contents:=d->'content'; pin:=d->'template'; operation:=d->>'operation';
 IF d->>'schema_version' IS DISTINCT FROM '1' OR d->>'record' IS DISTINCT FROM rid
 OR d->>'author' IS DISTINCT FROM a OR (d->>'revision')::bigint IS DISTINCT FROM expected+1
 OR operation IS NULL OR operation!~'^[0-9a-f]{32}$'
 OR jsonb_typeof(contents) IS DISTINCT FROM 'object'
 OR jsonb_typeof(contents->'title') IS DISTINCT FROM 'string'
 OR length(contents->>'title') NOT BETWEEN 1 AND 160 OR contents->>'title' IS NULL
 OR jsonb_typeof(contents->'evidence') IS DISTINCT FROM 'array'
 OR jsonb_array_length(contents->'evidence')>8 THEN
 RAISE EXCEPTION 'study request invalid' USING ERRCODE='22023'; END IF;
 FOREACH key IN ARRAY ARRAY['question','hypothesis','protocol','findings','decisions'] LOOP
  IF jsonb_typeof(contents->key) IS DISTINCT FROM 'string' OR length(contents->>key)>12000
  THEN RAISE EXCEPTION 'study text invalid' USING ERRCODE='22023'; END IF;
 END LOOP;
 FOR ref IN SELECT * FROM jsonb_array_elements(contents->'evidence') LOOP
  IF ref->>'kind' IS NULL OR ref->>'kind' NOT IN ('dataset','checkpoint','run','report','workspace','dashboard','document','repository')
  OR ref->>'id' IS NULL OR ref->>'id' !~ '^[A-Za-z0-9_][A-Za-z0-9_-]{0,127}$'
  OR ref->>'version' IS NULL OR ref->>'version' !~ '^[0-9a-f]{64}$'
  THEN RAISE EXCEPTION 'study evidence invalid' USING ERRCODE='22023'; END IF;
 END LOOP;
 SELECT * INTO pol FROM public.study_policy WHERE hub=h AND project=p AND id=d->>'policy' AND enabled FOR SHARE;
 IF NOT FOUND OR pol.body->>'environment'<>env OR (pol.body->>'classification'='restricted'
 AND NOT EXISTS(SELECT 1 FROM public.research_identity i WHERE i.login=research_login AND i.purpose='restricted'))
 THEN RAISE EXCEPTION 'study policy unavailable' USING ERRCODE='P0002'; END IF;
 SELECT * INTO retain FROM public.publication_policy WHERE id=pol.body->>'retention_policy'
 AND environment=env AND project=p AND lifecycle='active' FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'study retention unavailable' USING ERRCODE='P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||env||'/'||p,0));
 SELECT v.* INTO t FROM public.study_template_revision v JOIN public.study_template parent
 ON parent.hub=v.hub AND parent.project=v.project AND parent.id=v.id
 WHERE v.hub=h AND v.project=p AND v.id=pin->>'id' AND v.revision=(pin->>'revision')::bigint
 AND v.sha256=pin->>'sha256' AND pol.body->'templates' ? v.id;
 IF NOT FOUND THEN RAISE EXCEPTION 'study template unavailable' USING ERRCODE='P0002'; END IF;
 schema:=convert_from(t.body,'UTF8')::jsonb;
 IF (contents->>'status' IS NOT NULL AND NOT schema->'statuses' ? (contents->>'status'))
 OR (schema->>'require_status'='true' AND contents->>'status' IS NULL)
 THEN RAISE EXCEPTION 'study status invalid' USING ERRCODE='22023'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('study/'||h||'/'||p||'/'||rid,0));
 SELECT * INTO r FROM public.study_record WHERE hub=h AND project=p AND id=rid FOR UPDATE;
 IF NOT FOUND THEN
  IF expected<>0 OR observed IS NOT NULL THEN RAISE EXCEPTION 'study conflict' USING ERRCODE='40001'; END IF;
  INSERT INTO public.study_record VALUES(h,p,rid,a,pol.id,0,1,'private') RETURNING * INTO r;
 ELSIF NOT public.study_allowed(h,a,p,rid,TRUE) THEN
  RAISE EXCEPTION 'study unavailable' USING ERRCODE='P0002';
 END IF;
 IF r.policy_id<>pol.id THEN RAISE EXCEPTION 'study policy is immutable' USING ERRCODE='40001'; END IF;
 dg:=encode(sha256(raw),'hex');
 req:=encode(sha256(raw||convert_to('/'||expected||'/'||coalesce(observed,''),'UTF8')),'hex');
 SELECT * INTO prior FROM public.study_operation
 WHERE hub=h AND project=p AND record=rid AND id=operation;
 IF FOUND THEN
  IF prior.actor<>a OR prior.action<>'save' OR prior.request_sha256<>req
  THEN RAISE EXCEPTION 'study operation conflict' USING ERRCODE='40001'; END IF;
  IF NOT EXISTS(SELECT 1 FROM public.study_revision v JOIN public.publication_record pr ON pr.id=v.publication_id
  WHERE v.hub=h AND v.project=p AND v.record=rid AND v.revision=(prior.result->>'revision')::bigint
  AND pr.payload IS NOT NULL AND (pr.expires_at IS NULL OR pr.expires_at>clock_timestamp()))
  THEN RAISE EXCEPTION 'study revision unavailable' USING ERRCODE='P0002'; END IF;
  RETURN prior.result||'{"replayed":true}'::jsonb;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM public.study_template WHERE hub=h AND project=p AND id=t.id AND enabled)
 THEN RAISE EXCEPTION 'study template retired' USING ERRCODE='P0002'; END IF;
 head:=public.study_head(h,a,p,rid);
 IF r.revision<>expected OR (expected>0 AND head->>'etag' IS DISTINCT FROM observed)
 THEN RAISE EXCEPTION 'study conflict' USING ERRCODE='40001'; END IF;
 IF expected >= (pol.body->>'max_revisions')::bigint
 OR (expected=0 AND (SELECT count(*) FROM public.study_record WHERE hub=h AND project=p)
 > (pol.body->>'max_records')::bigint)
 OR coalesce((SELECT sum(octet_length(pr.payload)) FROM public.study_revision v
 JOIN public.publication_record pr ON pr.id=v.publication_id WHERE v.hub=h AND v.project=p),0)
 +octet_length(raw)>(pol.body->>'max_retained_bytes')::bigint
 THEN RAISE EXCEPTION 'study approved capacity exceeded' USING ERRCODE='54000'; END IF;
 SELECT status INTO previous_status FROM public.study_revision
 WHERE hub=h AND project=p AND record=rid AND revision=r.revision;
 IF previous_status IS DISTINCT FROM contents->>'status' AND schema->'transitions' ? previous_status
 AND (contents->>'status' IS NULL OR NOT (schema->'transitions'->previous_status) ? (contents->>'status'))
 THEN RAISE EXCEPTION 'study transition invalid' USING ERRCODE='22023'; END IF;
 INSERT INTO public.publication_record VALUES(pub,env,p,research_login,principal,'study',
 retain.id,retain.lifecycle,dg,raw,jsonb_build_object('study',rid,'revision',expected+1,
 'classification',pol.body->>'classification'),'[]',NULL,moment,
 moment+retain.minimum_seconds*interval '1 second',
 CASE WHEN retain.expiry_seconds IS NULL THEN NULL ELSE moment+retain.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.study_revision VALUES(h,p,rid,expected+1,pub,dg,a,moment,t.id,t.revision,contents->>'status');
 UPDATE public.study_record SET revision=expected+1 WHERE hub=h AND project=p AND id=rid;
 head:=public.study_head(h,a,p,rid);
 receipt:=jsonb_build_object('id',rid,'revision',expected+1,'sha256',dg,'etag',head->>'etag','replayed',false);
 INSERT INTO public.study_operation(hub,project,record,id,actor,action,request_sha256,result)
 VALUES(h,p,rid,operation,a,'save',req,receipt);
 RETURN receipt;
END $$;

CREATE FUNCTION study_template_publish(h TEXT,a TEXT,p TEXT,raw BYTEA,expected BIGINT,op TEXT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE project_row public.team_project; parent public.study_template; prior public.team_project_event;
 d JSONB; tid TEXT; dg TEXT; req TEXT; pin JSONB;
BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.team_project_allowed(h,a,p)
 THEN RAISE EXCEPTION 'study unavailable' USING ERRCODE='P0002'; END IF;
 SELECT * INTO project_row FROM public.team_project WHERE hub=h AND id=p FOR SHARE;
 IF a IS DISTINCT FROM project_row.body->>'owner' AND a IS DISTINCT FROM project_row.body->>'backup_owner'
 THEN RAISE EXCEPTION 'study configuration unavailable' USING ERRCODE='P0002'; END IF;
 IF project_row.environment='prod'
 THEN RAISE EXCEPTION 'study read only' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM public.study_control WHERE hub=h AND project=p AND enabled FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'study authority unavailable'; END IF;
 PERFORM 1 FROM public.workspace_user u JOIN public.research_identity i ON i.login=u.research_login
 WHERE u.hub=h AND u.username=a AND i.enabled FOR SHARE OF u,i;
 IF raw IS NULL OR octet_length(raw) NOT BETWEEN 1 AND 32000 OR op IS NULL
 OR op!~'^[0-9a-f]{32}$' OR expected NOT BETWEEN 0 AND 9007199254740990
 THEN RAISE EXCEPTION 'study template invalid' USING ERRCODE='22023'; END IF;
 d:=convert_from(raw,'UTF8')::jsonb; tid:=d->>'id';
 IF tid IS NULL OR tid!~'^[A-Za-z_][A-Za-z0-9_]{0,62}$'
 OR d->>'schema_version' IS DISTINCT FROM '1' OR jsonb_typeof(d->'fields') IS DISTINCT FROM 'array'
 OR jsonb_array_length(d->'fields')>16 OR jsonb_typeof(d->'statuses') IS DISTINCT FROM 'array'
 OR jsonb_array_length(d->'statuses')>16 OR jsonb_typeof(d->'transitions') IS DISTINCT FROM 'object'
 OR NOT EXISTS(SELECT 1 FROM public.study_policy s WHERE s.hub=h AND s.project=p AND s.enabled
 AND s.body->'templates' ? tid AND (s.body->>'classification'='internal'
 OR EXISTS(SELECT 1 FROM public.workspace_user u JOIN public.research_identity i
 ON i.login=u.research_login AND i.enabled WHERE u.hub=h AND u.username=a AND i.purpose='restricted')))
 THEN RAISE EXCEPTION 'study template invalid or unapproved' USING ERRCODE='22023'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('study_template/'||h||'/'||p||'/'||tid,0));
 dg:=encode(sha256(raw),'hex');
 req:=encode(sha256(raw||convert_to('/'||expected,'UTF8')),'hex');
 SELECT * INTO prior FROM public.team_project_event WHERE id=op;
 IF FOUND THEN
  IF prior.hub<>h OR prior.project<>p OR prior.actor<>a OR prior.operation<>'study_template_publish'
  OR prior.details->>'request_sha256' IS DISTINCT FROM req
  THEN RAISE EXCEPTION 'study template operation conflict' USING ERRCODE='40001'; END IF;
  RETURN jsonb_build_object('pin',prior.details->'pin','replayed',true);
 END IF;
 SELECT * INTO parent FROM public.study_template WHERE hub=h AND project=p AND id=tid FOR UPDATE;
 IF NOT FOUND OR NOT parent.enabled
 THEN RAISE EXCEPTION 'study template family unavailable' USING ERRCODE='P0002'; END IF;
 IF parent.revision<>expected THEN RAISE EXCEPTION 'study template conflict' USING ERRCODE='40001'; END IF;
 INSERT INTO public.study_template_revision VALUES(h,p,tid,expected+1,dg,raw);
 UPDATE public.study_template SET revision=expected+1 WHERE hub=h AND project=p AND id=tid;
 pin:=jsonb_build_object('id',tid,'revision',expected+1,'sha256',dg);
 INSERT INTO public.team_project_event(id,hub,project,actor,operation,version,details)
 VALUES(op,h,p,a,'study_template_publish',project_row.version,
 jsonb_build_object('pin',pin,'request_sha256',req));
 RETURN jsonb_build_object('pin',pin,'replayed',false);
END $$;

CREATE FUNCTION study_access(h TEXT,a TEXT,p TEXT,rid TEXT,request JSONB) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.study_record; head JSONB; prior public.study_operation; req TEXT;
 target TEXT:=request->>'username'; permission TEXT:=request->>'mode'; action TEXT:=request->>'action';
 op TEXT:=request->>'operation'; receipt JSONB;
BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.team_project_allowed(h,a,p)
 THEN RAISE EXCEPTION 'study unavailable' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.team_project WHERE hub=h AND id=p FOR SHARE;
 PERFORM 1 FROM public.study_control WHERE hub=h AND project=p AND enabled FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'study authority unavailable'; END IF;
 PERFORM 1 FROM public.workspace_user u JOIN public.research_identity i ON i.login=u.research_login
 WHERE u.hub=h AND u.username=a AND i.enabled FOR SHARE OF u,i;
 IF EXISTS(SELECT 1 FROM public.workspace_controller WHERE hub=h AND environment='prod')
 THEN RAISE EXCEPTION 'study read only' USING ERRCODE='42501'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('study/'||h||'/'||p||'/'||rid,0));
 SELECT * INTO r FROM public.study_record WHERE hub=h AND project=p AND id=rid FOR UPDATE;
 IF NOT FOUND OR r.owner<>a OR NOT public.study_allowed(h,a,p,rid,TRUE)
 THEN RAISE EXCEPTION 'study unavailable' USING ERRCODE='P0002'; END IF;
 IF op IS NULL OR op!~'^[0-9a-f]{32}$' OR action IS NULL OR action NOT IN ('grant','visibility')
 THEN RAISE EXCEPTION 'study access invalid' USING ERRCODE='22023'; END IF;
 req:=encode(sha256(convert_to(request::text,'UTF8')),'hex');
 SELECT * INTO prior FROM public.study_operation WHERE hub=h AND project=p AND record=rid AND id=op;
 IF FOUND THEN
  IF prior.actor<>a OR prior.action<>action OR prior.request_sha256<>req
  THEN RAISE EXCEPTION 'study operation conflict' USING ERRCODE='40001'; END IF;
  RETURN prior.result||'{"replayed":true}'::jsonb;
 END IF;
 head:=public.study_head(h,a,p,rid);
 IF r.revision IS DISTINCT FROM (request->>'expected_revision')::bigint
 OR head->>'etag' IS DISTINCT FROM request->>'expected_etag'
 THEN RAISE EXCEPTION 'study conflict' USING ERRCODE='40001'; END IF;
 IF action='grant' THEN
  IF target IS NULL OR target=a OR permission IS NULL OR permission NOT IN ('view','edit','revoke')
  OR NOT public.team_project_allowed(h,target,p) THEN
   RAISE EXCEPTION 'study target unavailable' USING ERRCODE='P0002'; END IF;
  IF permission='revoke' THEN
   DELETE FROM public.study_grant WHERE hub=h AND project=p AND record=rid AND username=target;
  ELSE
   IF NOT EXISTS(SELECT 1 FROM public.study_grant WHERE hub=h AND project=p AND record=rid AND username=target)
   AND (SELECT count(*) FROM public.study_grant WHERE hub=h AND project=p AND record=rid)>=100
   THEN RAISE EXCEPTION 'study grant bound' USING ERRCODE='22023'; END IF;
   INSERT INTO public.study_grant VALUES(h,p,rid,target,permission)
   ON CONFLICT(hub,project,record,username) DO UPDATE SET mode=excluded.mode;
  END IF;
 ELSE
  IF request->>'visibility' NOT IN ('private','project') OR request->>'visibility' IS NULL
  OR (request->>'visibility'='project' AND NOT EXISTS(SELECT 1 FROM public.study_policy
  WHERE hub=h AND project=p AND id=r.policy_id AND body->>'allow_project_visibility'='true'))
  THEN RAISE EXCEPTION 'study visibility denied' USING ERRCODE='22023'; END IF;
  UPDATE public.study_record SET visibility=request->>'visibility' WHERE hub=h AND project=p AND id=rid;
 END IF;
 UPDATE public.study_record SET acl_version=acl_version+1 WHERE hub=h AND project=p AND id=rid;
 head:=public.study_head(h,a,p,rid);
 receipt:=jsonb_build_object('id',rid,'revision',r.revision,'sha256',head->>'sha256',
 'etag',head->>'etag','replayed',false);
 INSERT INTO public.study_operation(hub,project,record,id,actor,action,request_sha256,result)
 VALUES(h,p,rid,op,a,action,req,receipt);
 RETURN receipt;
END $$;
DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND starts_with(proname,'study_') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
