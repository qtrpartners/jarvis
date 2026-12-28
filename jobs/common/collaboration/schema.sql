-- Owner-only migration, after workspaces/schema.sql. No end-user SQL grants.
BEGIN;
CREATE TABLE collaboration_document (
 id TEXT PRIMARY KEY CHECK(id~'^[a-z][a-z0-9_]{0,47}$'),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 owner TEXT NOT NULL REFERENCES workspace_user(username),
 account TEXT NOT NULL UNIQUE CHECK(account='rtc_'||id),
 uid BIGINT NOT NULL UNIQUE CHECK(uid BETWEEN 100001 AND 2000000000),
 policy_id TEXT NOT NULL REFERENCES workspace_policy(id),
 filename TEXT NOT NULL CHECK(filename~'^[a-z][a-z0-9_]{0,47}\.ipynb$'),
 epoch BIGINT NOT NULL DEFAULT 1 CHECK(epoch>0),
 state TEXT NOT NULL DEFAULT 'ready' CHECK(state IN ('ready','restoring','disabled')),
 latest_snapshot TEXT
);
CREATE TABLE collaboration_grant (
 document_id TEXT NOT NULL REFERENCES collaboration_document(id),
 username TEXT NOT NULL REFERENCES workspace_user(username),
 mode TEXT NOT NULL CHECK(mode IN ('view','edit')),
 PRIMARY KEY(document_id,username)
);
CREATE TABLE collaboration_session (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),
 document_id TEXT NOT NULL REFERENCES collaboration_document(id),
 username TEXT NOT NULL REFERENCES collaboration_document(account),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 policy_id TEXT NOT NULL REFERENCES workspace_policy(id),
 epoch BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL, deadline TIMESTAMPTZ NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('starting','running','stopping','stopped','revoked','failed','ttl','idle')),
 container_id TEXT, attempt_id TEXT, stopped_at TIMESTAMPTZ, CHECK(deadline>created_at)
);
CREATE UNIQUE INDEX collaboration_one_live ON collaboration_session(document_id)
 WHERE status IN ('starting','running','stopping');
CREATE TABLE collaboration_snapshot (
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES collaboration_document(id),
 epoch BIGINT NOT NULL, session_id TEXT REFERENCES collaboration_session(id),
 publication_id TEXT NOT NULL UNIQUE REFERENCES publication_record(id),
 actor TEXT NOT NULL REFERENCES workspace_user(username),
 actor_type TEXT NOT NULL CHECK(actor_type IN ('user','platform')),
 created_at TIMESTAMPTZ NOT NULL, sha256 TEXT NOT NULL
);
-- One transaction lock covers both registries, including concurrent owner writes.
CREATE FUNCTION collaboration_unique_identity() RETURNS TRIGGER LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 PERFORM pg_advisory_xact_lock(hashtextextended('workspace/native_identity',0));
 IF TG_TABLE_NAME='workspace_user' THEN
  IF EXISTS(SELECT 1 FROM public.collaboration_document WHERE uid=NEW.uid OR account=NEW.username)
  THEN RAISE EXCEPTION 'workspace identity collision'; END IF;
 ELSE
  IF EXISTS(SELECT 1 FROM public.workspace_user WHERE uid=NEW.uid OR username=NEW.account)
  THEN RAISE EXCEPTION 'collaboration identity collision'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER collaboration_identity BEFORE INSERT OR UPDATE OF uid,account ON collaboration_document
 FOR EACH ROW EXECUTE FUNCTION collaboration_unique_identity();
CREATE TRIGGER collaboration_identity BEFORE INSERT OR UPDATE OF uid,username ON workspace_user
 FOR EACH ROW EXECUTE FUNCTION collaboration_unique_identity();

CREATE FUNCTION collaboration_allowed(h TEXT,a TEXT,did TEXT,e BIGINT,editing BOOLEAN)
 RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT public.workspace_live(a,h) AND EXISTS(SELECT 1 FROM public.collaboration_document d
 WHERE d.id=did AND d.hub=h AND d.epoch=e AND d.state='ready'
 AND public.workspace_live(d.owner,h) AND (d.owner=a OR EXISTS(
 SELECT 1 FROM public.collaboration_grant g WHERE g.document_id=d.id AND g.username=a
 AND (NOT editing OR g.mode='edit'))))
$$;
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['collaboration_document','collaboration_grant',
 'collaboration_session','collaboration_snapshot'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;
CREATE POLICY broker ON collaboration_document FOR SELECT USING(workspace_controlled(hub));
CREATE POLICY broker ON collaboration_grant FOR SELECT USING(EXISTS(
 SELECT 1 FROM collaboration_document d WHERE d.id=document_id));
CREATE POLICY broker ON collaboration_session USING(workspace_controlled(hub)) WITH CHECK(workspace_controlled(hub));
CREATE POLICY broker ON collaboration_snapshot FOR SELECT USING(EXISTS(
 SELECT 1 FROM collaboration_document d WHERE d.id=document_id));

CREATE FUNCTION collaboration_grant_set(h TEXT,a TEXT,did TEXT,target TEXT,permission TEXT)
 RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE d public.collaboration_document; BEGIN
 PERFORM pg_advisory_xact_lock(hashtextextended('collaboration/'||h||'/'||did,0));
 SELECT * INTO d FROM public.collaboration_document WHERE id=did AND hub=h FOR UPDATE;
 IF NOT FOUND OR d.owner<>a OR NOT public.collaboration_allowed(h,a,did,d.epoch,FALSE)
 OR NOT public.workspace_live(target,h) OR target=d.owner OR permission NOT IN ('view','edit','revoke')
 THEN RAISE EXCEPTION 'collaboration grant denied'; END IF;
 IF permission='revoke' THEN
  DELETE FROM public.collaboration_grant WHERE document_id=did AND username=target;
 ELSE
  INSERT INTO public.collaboration_grant VALUES(did,target,permission)
  ON CONFLICT(document_id,username) DO UPDATE SET mode=excluded.mode;
 END IF;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,a,did,
 'collaboration_grant_'||permission||':'||target||':epoch='||d.epoch,NULL,NULL,clock_timestamp());
END $$;
CREATE FUNCTION collaboration_snapshot_put(h TEXT,a TEXT,did TEXT,e BIGINT,sid TEXT,body BYTEA,platform BOOLEAN)
 RETURNS TEXT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE d public.collaboration_document; u public.workspace_user; c public.workspace_controller;
 p public.publication_policy; source JSONB;
 rid TEXT:=replace(gen_random_uuid()::text,'-',''); cid TEXT:=replace(gen_random_uuid()::text,'-','');
 dg TEXT; moment TIMESTAMPTZ:=clock_timestamp(); BEGIN
 SELECT * INTO c FROM public.workspace_controller WHERE hub=h;
 PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||c.environment||'/'||c.project,0));
 PERFORM pg_advisory_xact_lock(hashtextextended('collaboration/'||h||'/'||did,0));
 SELECT * INTO d FROM public.collaboration_document WHERE id=did AND hub=h FOR UPDATE;
 IF NOT FOUND OR NOT public.collaboration_allowed(h,a,did,e,TRUE)
 OR (platform AND a<>d.owner) OR body IS NULL OR octet_length(body)>4000000
 THEN RAISE EXCEPTION 'collaboration snapshot denied'; END IF;
 IF sid IS NULL THEN
  IF EXISTS(SELECT 1 FROM public.collaboration_session WHERE document_id=did AND status IN ('starting','running','stopping'))
  THEN RAISE EXCEPTION 'live snapshot requires authoritative room'; END IF;
 ELSIF NOT EXISTS(SELECT 1 FROM public.collaboration_session WHERE id=sid AND document_id=did AND epoch=e AND status='running')
 THEN RAISE EXCEPTION 'collaboration session denied'; END IF;
 source:=convert_from(body,'UTF8')::jsonb;
 IF source->>'nbformat' IS DISTINCT FROM '4' OR jsonb_typeof(source->'cells') IS DISTINCT FROM 'array'
 OR jsonb_array_length(source->'cells')>1000 THEN RAISE EXCEPTION 'collaboration source denied'; END IF;
 SELECT * INTO u FROM public.workspace_user WHERE username=d.owner;
 SELECT pp.* INTO p FROM public.workspace_policy wp JOIN public.publication_policy pp
 ON pp.id=wp.policy->>'retention_policy' WHERE wp.id=d.policy_id
 AND pp.environment=c.environment AND pp.project=c.project AND pp.lifecycle IN ('active','scratch') FOR SHARE OF pp;
 IF NOT FOUND THEN RAISE EXCEPTION 'collaboration retention denied'; END IF;
 dg:=encode(sha256(body),'hex');
 INSERT INTO public.publication_record VALUES(rid,c.environment,c.project,u.research_login,
 u.binding->'analysis'->>'principal','scratch',p.id,p.lifecycle,dg,body,
 jsonb_build_object('collaboration',did,'epoch',e,'snapshot',cid,'actor',a,
 'actor_type',CASE WHEN platform THEN 'platform' ELSE 'user' END),'[]',NULL,
 moment,moment+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE moment+p.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.collaboration_snapshot VALUES(cid,did,e,sid,rid,a,
 CASE WHEN platform THEN 'platform' ELSE 'user' END,moment,dg);
 UPDATE public.collaboration_document SET latest_snapshot=cid WHERE id=did;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,a,did,
 CASE WHEN platform THEN 'collaboration_checkpoint' ELSE 'collaboration_snapshot' END,sid,dg,moment);
 RETURN cid;
END $$;
CREATE FUNCTION collaboration_snapshot_get(h TEXT,a TEXT,did TEXT,cid TEXT)
 RETURNS BYTEA LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE d public.collaboration_document; body BYTEA; BEGIN
 SELECT * INTO d FROM public.collaboration_document WHERE id=did AND hub=h;
 IF NOT FOUND OR NOT (public.collaboration_allowed(h,a,did,d.epoch,FALSE)
 OR (d.state='restoring' AND d.owner=a AND public.workspace_live(a,h)))
 THEN RAISE EXCEPTION 'collaboration source denied'; END IF;
 SELECT p.payload INTO body FROM public.collaboration_snapshot s JOIN public.publication_record p ON p.id=s.publication_id
 WHERE s.id=cid AND s.document_id=did AND p.payload IS NOT NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'collaboration snapshot unavailable'; END IF;
 RETURN body;
END $$;
CREATE FUNCTION collaboration_restore_begin(h TEXT,a TEXT,did TEXT,e BIGINT,cid TEXT)
 RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE d public.collaboration_document; BEGIN
 PERFORM pg_advisory_xact_lock(hashtextextended('collaboration/'||h||'/'||did,0));
 SELECT * INTO d FROM public.collaboration_document WHERE id=did AND hub=h FOR UPDATE;
 IF NOT FOUND OR d.owner<>a OR NOT public.collaboration_allowed(h,a,did,e,TRUE)
 THEN RAISE EXCEPTION 'collaboration restore denied or conflicting'; END IF;
 PERFORM public.collaboration_snapshot_get(h,a,did,cid);
 UPDATE public.collaboration_document SET epoch=epoch+1,state='restoring',latest_snapshot=cid WHERE id=did;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,a,did,
 'collaboration_restore_begin:epoch='||(d.epoch+1),NULL,NULL,clock_timestamp());
 RETURN d.epoch+1;
END $$;
CREATE FUNCTION collaboration_restore_finish(h TEXT,a TEXT,did TEXT,e BIGINT)
 RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.workspace_live(a,h) OR EXISTS(SELECT 1 FROM public.collaboration_session
 WHERE document_id=did AND status IN ('starting','running','stopping'))
 THEN RAISE EXCEPTION 'collaboration restore unresolved'; END IF;
 UPDATE public.collaboration_document SET state='ready' WHERE id=did AND hub=h AND owner=a AND epoch=e AND state='restoring';
 IF NOT FOUND THEN RAISE EXCEPTION 'collaboration restore denied'; END IF;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,a,did,
 'collaboration_restore_finish:epoch='||e,NULL,NULL,clock_timestamp());
END $$;
DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND starts_with(proname,'collaboration_') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
