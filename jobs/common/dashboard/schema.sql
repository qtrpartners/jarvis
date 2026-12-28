-- Append-only owner migration after governance/publication/workspaces.
-- Live application records are separate from report records and renderer schemas.
BEGIN;
CREATE TABLE dashboard_app (
 id TEXT PRIMARY KEY CHECK(id~'^[a-z][a-z0-9_]{0,31}$'),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 owner TEXT NOT NULL REFERENCES workspace_user(username),
 version BIGINT NOT NULL DEFAULT 0 CHECK(version>=0),
 state TEXT NOT NULL DEFAULT 'unpublished' CHECK(state IN ('unpublished','active','recovery_blocked')),
 active_release TEXT, active_review TEXT
);
CREATE TABLE dashboard_group (
 id TEXT NOT NULL CHECK(id~'^[a-z][a-z0-9_]{0,62}$'),
 hub TEXT NOT NULL REFERENCES workspace_controller(hub),
 revision BIGINT NOT NULL CHECK(revision>=1), enabled BOOLEAN NOT NULL DEFAULT FALSE,
 PRIMARY KEY(hub,id)
);
CREATE TABLE dashboard_group_member (
 hub TEXT NOT NULL, group_id TEXT NOT NULL,
 username TEXT NOT NULL REFERENCES workspace_user(username),
 PRIMARY KEY(hub,group_id,username),
 FOREIGN KEY(hub,group_id) REFERENCES dashboard_group(hub,id)
);
CREATE TABLE dashboard_viewer (
 app_id TEXT NOT NULL REFERENCES dashboard_app(id),
 username TEXT NOT NULL REFERENCES workspace_user(username),
 account TEXT NOT NULL UNIQUE REFERENCES workspace_user(username),
 PRIMARY KEY(app_id,username), CHECK(username<>account)
);
CREATE TABLE dashboard_release (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),
 app_id TEXT NOT NULL REFERENCES dashboard_app(id),
 publication_id TEXT NOT NULL UNIQUE REFERENCES publication_record(id),
 author_login TEXT NOT NULL REFERENCES research_identity(login),
 sha256 TEXT NOT NULL CHECK(sha256~'^[0-9a-f]{64}$'), created_at TIMESTAMPTZ NOT NULL,
 authorization_envelope JSONB NOT NULL
);
CREATE TABLE dashboard_review (
 id TEXT PRIMARY KEY CHECK(id~'^[0-9a-f]{32}$'),
 release_id TEXT NOT NULL REFERENCES dashboard_release(id),
 reviewer_login TEXT NOT NULL REFERENCES research_identity(login),
 reviewer_principal TEXT NOT NULL, sha256 TEXT NOT NULL,
 reviewed_at TIMESTAMPTZ NOT NULL, expires_at TIMESTAMPTZ NOT NULL,
 revoked_at TIMESTAMPTZ
);
ALTER TABLE dashboard_app ADD FOREIGN KEY(active_release) REFERENCES dashboard_release(id);
ALTER TABLE dashboard_app ADD FOREIGN KEY(active_review) REFERENCES dashboard_review(id);
CREATE TABLE dashboard_grant (
 app_id TEXT NOT NULL REFERENCES dashboard_app(id),
 kind TEXT NOT NULL CHECK(kind IN ('user','group')), target TEXT NOT NULL,
 PRIMARY KEY(app_id,kind,target)
);
CREATE TABLE dashboard_session (
 session_id TEXT PRIMARY KEY REFERENCES workspace_session(id),
 app_id TEXT NOT NULL REFERENCES dashboard_app(id),
 username TEXT NOT NULL REFERENCES workspace_user(username),
 account TEXT NOT NULL REFERENCES workspace_user(username),
 release_id TEXT NOT NULL REFERENCES dashboard_release(id),
 version BIGINT NOT NULL CHECK(version>0)
);
CREATE TABLE dashboard_change (
 request_id TEXT PRIMARY KEY CHECK(request_id~'^[0-9a-f]{32}$'),
 app_id TEXT NOT NULL REFERENCES dashboard_app(id), actor TEXT NOT NULL,
 operation TEXT NOT NULL, review_id TEXT, expected_version BIGINT NOT NULL,
 result_version BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL
);
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['dashboard_app','dashboard_group','dashboard_group_member',
 'dashboard_viewer','dashboard_release','dashboard_review','dashboard_grant',
 'dashboard_session','dashboard_change'] LOOP
  EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC',t);
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY owner_maintenance ON public.%I TO %I USING(true) WITH CHECK(true)',t,current_user);
 END LOOP;
END $$;
CREATE POLICY broker ON dashboard_app FOR SELECT USING(workspace_controlled(hub));
CREATE POLICY broker ON dashboard_group FOR SELECT USING(workspace_controlled(hub));
CREATE POLICY broker ON dashboard_group_member FOR SELECT USING(workspace_controlled(hub));
DO $$ DECLARE t TEXT; BEGIN
 FOREACH t IN ARRAY ARRAY['dashboard_viewer','dashboard_release','dashboard_grant',
 'dashboard_session','dashboard_change'] LOOP
  EXECUTE format('CREATE POLICY broker ON public.%I FOR SELECT USING(EXISTS(SELECT 1 FROM public.dashboard_app a WHERE a.id=app_id AND public.workspace_controlled(a.hub)))',t);
 END LOOP;
END $$;
CREATE POLICY broker ON dashboard_review FOR SELECT USING(EXISTS(
 SELECT 1 FROM dashboard_release r JOIN dashboard_app a ON a.id=r.app_id
 WHERE r.id=release_id AND workspace_controlled(a.hub)));

CREATE FUNCTION dashboard_person() RETURNS TEXT LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT w.username FROM public.workspace_user w JOIN public.research_identity i ON i.login=w.research_login
 WHERE w.research_login=session_user AND w.enabled AND i.enabled
 AND i.environment=w.binding->'analysis'->>'environment'
 AND i.project=w.binding->'analysis'->>'project' AND i.principal=w.binding->'analysis'->>'principal'
 AND NOT starts_with(w.issuer,'jarvis-dashboard/') AND current_setting('role')='none'
$$;
CREATE FUNCTION dashboard_manager(h TEXT,app TEXT,actor TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.dashboard_app a JOIN public.workspace_user w ON w.username=a.owner
 JOIN public.research_identity i ON i.login=w.research_login
 WHERE a.id=app AND a.hub=h AND a.owner=actor AND w.hub=h AND w.enabled AND i.enabled
 AND NOT starts_with(w.issuer,'jarvis-dashboard/')
 AND (public.workspace_controlled(h) OR actor=public.dashboard_person()))
$$;
CREATE FUNCTION dashboard_lock(h TEXT,retention BOOLEAN DEFAULT FALSE) RETURNS VOID LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE c public.workspace_controller; BEGIN
 SELECT * INTO c FROM public.workspace_controller WHERE hub=h;
 IF retention THEN
  PERFORM pg_advisory_xact_lock(hashtextextended('publication_retention/'||c.environment||'/'||c.project,0));
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('workspace/'||c.environment||'/'||c.project,0));
END $$;
CREATE FUNCTION dashboard_release_live(rid TEXT,selected_account TEXT DEFAULT NULL) RETURNS BOOLEAN LANGUAGE plpgsql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.dashboard_release; a public.dashboard_app; body JSONB; item RECORD; w public.workspace_user;
 p public.workspace_policy; c public.workspace_controller; BEGIN
 SELECT * INTO r FROM public.dashboard_release WHERE id=rid;
 IF NOT FOUND THEN RETURN FALSE; END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE id=r.app_id;
 SELECT * INTO c FROM public.workspace_controller WHERE hub=a.hub AND enabled;
 SELECT r.authorization_envelope INTO body FROM public.publication_record
 WHERE id=r.publication_id AND payload IS NOT NULL AND sha256=r.sha256;
 IF body IS NULL OR c.hub IS NULL OR body->>'kind' IS DISTINCT FROM 'live_dashboard'
 OR body->>'app' IS DISTINCT FROM a.id OR body->'manifest'->'request'->>'environment' IS DISTINCT FROM c.environment
 OR body->'manifest'->'request'->>'project' IS DISTINCT FROM c.project
 OR jsonb_typeof(body->'data_bindings') IS DISTINCT FROM 'object'
 OR body->'data_bindings'='{}'::jsonb THEN RETURN FALSE; END IF;
 SELECT * INTO p FROM public.workspace_policy WHERE id=body->>'workspace_policy' AND hub=a.hub;
 IF NOT FOUND OR p.policy->>'image_digest' IS DISTINCT FROM body->'manifest'->'request'->>'image_digest'
 OR p.policy->'profile'->>'lock_hash' IS DISTINCT FROM body->'manifest'->'request'->>'dependency_lock_hash'
 OR (p.policy->>'ttl_seconds')::integer>least(900,coalesce((body->'limits'->>'ttl_seconds')::integer,900))
 OR (p.policy->>'idle_seconds')::integer>least(120,coalesce((body->'limits'->>'idle_seconds')::integer,120))
 OR (p.policy->>'pids')::integer>128 OR p.policy->>'resource'<>'small'
 THEN RETURN FALSE; END IF;
 IF selected_account IS NOT NULL AND NOT body->'data_bindings' ? selected_account THEN RETURN FALSE; END IF;
 FOR item IN SELECT key,value FROM jsonb_each_text(body->'data_bindings')
 WHERE selected_account IS NULL OR key=selected_account LOOP
  SELECT u.* INTO w FROM public.dashboard_viewer v JOIN public.workspace_user u ON u.username=v.account
   JOIN public.research_identity i ON i.login=u.research_login
   WHERE v.app_id=a.id AND v.account=item.key AND u.hub=a.hub AND u.enabled AND i.enabled
   AND i.principal='dashboard_'||a.id AND i.environment=c.environment AND i.project=c.project
   AND u.issuer='jarvis-dashboard/'||a.hub||'/'||a.id AND u.policy_id=p.id
   AND encode(sha256(convert_to(u.binding_exact,'UTF8')),'hex')=item.value;
  IF NOT FOUND OR NOT public.publication_inputs_allowed(w.research_login,body->'manifest'->'inputs','report')
  OR EXISTS(SELECT 1 FROM jsonb_each(w.binding->'analysis'->'data'->'sources') src
   JOIN public.workspace_user author ON author.username=a.owner
   WHERE EXISTS(SELECT 1 FROM jsonb_each(author.binding->'analysis'->'data'->'sources') old
    WHERE src.value->>'user'=old.value->>'user'))
  THEN RETURN FALSE; END IF;
 END LOOP;
 RETURN TRUE;
END $$;
CREATE FUNCTION dashboard_review_live(review TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.dashboard_review v JOIN public.dashboard_release r ON r.id=v.release_id
 JOIN public.research_identity reviewer ON reviewer.login=v.reviewer_login
 JOIN public.research_identity author ON author.login=r.author_login
 JOIN public.publication_capability cap ON cap.login=reviewer.login AND cap.capability='review'
 WHERE v.id=review AND v.revoked_at IS NULL AND v.sha256=r.sha256
 AND reviewer.enabled AND author.enabled AND reviewer.environment=author.environment
 AND reviewer.project=author.project AND reviewer.login<>author.login
 AND reviewer.principal<>author.principal)
$$;
CREATE FUNCTION dashboard_allowed(h TEXT,actor TEXT,app TEXT) RETURNS BOOLEAN LANGUAGE plpgsql STABLE
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.dashboard_app; body JSONB; BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.workspace_live(actor,h) THEN RETURN FALSE; END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE id=app AND hub=h AND state='active';
 IF NOT FOUND OR NOT public.dashboard_review_live(a.active_review)
 THEN RETURN FALSE; END IF;
 SELECT r.authorization_envelope INTO body FROM public.dashboard_release r
 JOIN public.publication_record p ON p.id=r.publication_id WHERE r.id=a.active_release AND p.payload IS NOT NULL;
 IF NOT EXISTS(SELECT 1 FROM public.dashboard_viewer v WHERE v.app_id=a.id AND v.username=actor
  AND body->'data_bindings' ? v.account AND public.dashboard_release_live(a.active_release,v.account))
 THEN RETURN FALSE; END IF;
 RETURN EXISTS(SELECT 1 FROM public.dashboard_grant g WHERE g.app_id=a.id AND (
  (g.kind='user' AND g.target=actor AND body->'audience_users' ? actor)
  OR (g.kind='group' AND body->'audience_groups' ? g.target AND EXISTS(
    SELECT 1 FROM public.dashboard_group group_authority JOIN public.dashboard_group_member member
    ON member.hub=group_authority.hub AND member.group_id=group_authority.id
    WHERE group_authority.hub=h AND group_authority.id=g.target AND group_authority.enabled
    AND member.username=actor))));
END $$;
CREATE FUNCTION dashboard_prepare(app TEXT,body BYTEA,policy TEXT) RETURNS TEXT LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE who public.research_identity; a public.dashboard_app; c public.workspace_controller;
 p public.publication_policy; data JSONB; rid TEXT:=replace(gen_random_uuid()::text,'-','');
 pid TEXT:=replace(gen_random_uuid()::text,'-',''); dg TEXT; moment TIMESTAMPTZ:=clock_timestamp(); BEGIN
 who:=public.publication_actor();
 SELECT * INTO a FROM public.dashboard_app WHERE id=app AND owner=public.dashboard_person();
 IF NOT FOUND THEN RAISE EXCEPTION 'dashboard author denied'; END IF;
 PERFORM public.dashboard_lock(a.hub,TRUE);
 SELECT * INTO c FROM public.workspace_controller WHERE hub=a.hub AND enabled;
 SELECT * INTO p FROM public.publication_policy WHERE id=policy AND environment=c.environment AND project=c.project
 AND lifecycle IN ('published','regulated') AND minimum_seconds>=604800;
 IF NOT FOUND OR octet_length(body)>10000000 THEN RAISE EXCEPTION 'dashboard retention denied'; END IF;
 data:=convert_from(body,'UTF8')::jsonb; dg:=encode(sha256(body),'hex');
 IF data->>'kind' IS DISTINCT FROM 'live_dashboard' OR data->>'app' IS DISTINCT FROM a.id
 OR data->'manifest'->'request'->>'actor' IS DISTINCT FROM who.principal
 OR data->'manifest'->'request'->>'environment' IS DISTINCT FROM who.environment
 OR data->'manifest'->'request'->>'project' IS DISTINCT FROM who.project
 OR data->>'cache_mode' IS DISTINCT FROM 'bypass'
 OR NOT public.publication_inputs_allowed(who.login,data->'manifest'->'inputs','report')
 THEN RAISE EXCEPTION 'dashboard source provenance denied'; END IF;
 INSERT INTO public.publication_record VALUES(pid,who.environment,who.project,who.login,who.principal,
 'scratch',p.id,p.lifecycle,dg,body,jsonb_build_object('record_type','live_dashboard','app',a.id),
 data->'manifest'->'inputs',NULL,moment,moment+p.minimum_seconds*interval '1 second',
 CASE WHEN p.expiry_seconds IS NULL THEN NULL ELSE moment+p.expiry_seconds*interval '1 second' END,NULL);
 INSERT INTO public.dashboard_release VALUES(rid,a.id,pid,who.login,dg,moment,
 (data-'source'-'manifest')||jsonb_build_object('manifest',jsonb_build_object(
 'inputs',data->'manifest'->'inputs','request',jsonb_build_object(
 'environment',data->'manifest'->'request'->>'environment',
 'project',data->'manifest'->'request'->>'project',
 'image_digest',data->'manifest'->'request'->>'image_digest',
 'dependency_lock_hash',data->'manifest'->'request'->>'dependency_lock_hash'))));
 IF NOT public.dashboard_release_live(rid) THEN RAISE EXCEPTION 'dashboard data or runtime envelope denied'; END IF;
 PERFORM public.publication_log('dashboard_prepare',pid,dg,rid); RETURN rid;
END $$;
CREATE FUNCTION dashboard_review_release(rid TEXT,ttl INTEGER) RETURNS TEXT LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE who public.research_identity; r public.dashboard_release; author public.research_identity;
 vid TEXT:=replace(gen_random_uuid()::text,'-',''); BEGIN
 who:=public.publication_actor();
 SELECT * INTO r FROM public.dashboard_release WHERE id=rid;
 SELECT * INTO author FROM public.research_identity WHERE login=r.author_login;
 IF r.id IS NULL OR NOT public.publication_has_capability('review') OR who.login=author.login
 OR who.principal=author.principal OR who.environment<>author.environment OR who.project<>author.project
 OR ttl NOT BETWEEN 1 AND 86400 OR NOT public.dashboard_release_live(rid)
 THEN RAISE EXCEPTION 'dashboard independent review denied'; END IF;
 INSERT INTO public.dashboard_review VALUES(vid,rid,who.login,who.principal,r.sha256,
 clock_timestamp(),clock_timestamp()+ttl*interval '1 second',NULL);
 PERFORM public.publication_log('dashboard_review',r.publication_id,r.sha256,vid); RETURN vid;
END $$;
CREATE FUNCTION dashboard_review_revoke(vid TEXT) RETURNS VOID LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE who public.research_identity; v public.dashboard_review; BEGIN
 who:=public.publication_actor(); SELECT * INTO v FROM public.dashboard_review WHERE id=vid;
 IF NOT FOUND OR NOT ((v.reviewer_login=who.login AND public.publication_has_capability('review'))
 OR public.publication_has_capability('operate')) THEN RAISE EXCEPTION 'dashboard review revoke denied'; END IF;
 UPDATE public.dashboard_review SET revoked_at=clock_timestamp() WHERE id=vid;
 PERFORM public.publication_log('dashboard_review_revoke',NULL,v.sha256,vid);
END $$;
CREATE FUNCTION dashboard_grant_set(h TEXT,actor TEXT,app TEXT,kind TEXT,target TEXT,enabled BOOLEAN)
 RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.dashboard_app; body JSONB; BEGIN
 PERFORM public.dashboard_lock(h);
 IF NOT public.dashboard_manager(h,app,actor) OR kind NOT IN ('user','group')
 THEN RAISE EXCEPTION 'dashboard manager denied'; END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE id=app AND hub=h AND state='active';
 SELECT r.authorization_envelope INTO body FROM public.dashboard_release r
 JOIN public.publication_record p ON p.id=r.publication_id WHERE r.id=a.active_release AND p.payload IS NOT NULL;
 IF enabled AND ((kind='user' AND NOT coalesce(body->'audience_users' ? target,FALSE))
 OR (kind='group' AND NOT coalesce(body->'audience_groups' ? target,FALSE)))
 THEN RAISE EXCEPTION 'dashboard grant outside reviewed envelope'; END IF;
 IF enabled THEN INSERT INTO public.dashboard_grant VALUES(app,kind,target) ON CONFLICT DO NOTHING;
 ELSE DELETE FROM public.dashboard_grant WHERE app_id=app AND dashboard_grant.kind=dashboard_grant_set.kind
 AND dashboard_grant.target=dashboard_grant_set.target; END IF;
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,actor,app,
 'dashboard_grant_'||kind||':'||target||':'||enabled,NULL,NULL,clock_timestamp());
END $$;
CREATE FUNCTION dashboard_activate(h TEXT,actor TEXT,app TEXT,review TEXT,expected BIGINT,request TEXT)
 RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.dashboard_app; v public.dashboard_review; r public.dashboard_release;
 old_change public.dashboard_change; next_version BIGINT; BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard controller activation denied'; END IF;
 PERFORM public.dashboard_lock(h,TRUE);
 SELECT * INTO old_change FROM public.dashboard_change WHERE request_id=request;
 IF FOUND THEN
  IF (old_change.app_id,old_change.actor,old_change.operation,old_change.review_id,old_change.expected_version)
   IS DISTINCT FROM (app,actor,'activate',review,expected) THEN RAISE EXCEPTION 'dashboard request conflict'; END IF;
  RETURN old_change.result_version;
 END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE id=app AND hub=h FOR UPDATE;
 SELECT * INTO v FROM public.dashboard_review WHERE id=review;
 SELECT * INTO r FROM public.dashboard_release WHERE id=v.release_id AND app_id=app;
 IF a.version<>expected OR a.state='recovery_blocked' OR r.id IS NULL
 OR NOT public.dashboard_review_live(review) OR v.expires_at<=clock_timestamp()
 OR NOT public.dashboard_release_live(r.id) THEN RAISE EXCEPTION 'dashboard activation stale or denied'; END IF;
 next_version:=a.version+1;
 UPDATE public.dashboard_app SET version=next_version,state='active',active_release=r.id,active_review=v.id WHERE id=a.id;
 INSERT INTO public.publication_hold VALUES(r.publication_id,'dashboard_active:'||app,session_user,clock_timestamp(),NULL,NULL)
 ON CONFLICT(record_id,ticket) DO UPDATE SET released_at=NULL,released_by=NULL;
 IF a.active_release IS NOT NULL AND a.active_release<>r.id THEN
  UPDATE public.publication_hold SET released_at=clock_timestamp(),released_by=session_user
  WHERE ticket='dashboard_active:'||app AND record_id=(SELECT publication_id FROM public.dashboard_release WHERE id=a.active_release);
 END IF;
 INSERT INTO public.dashboard_change VALUES(request,app,actor,'activate',review,expected,next_version,clock_timestamp());
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,actor,app,
 'dashboard_activate',NULL,r.sha256,clock_timestamp());
 RETURN next_version;
END $$;
CREATE FUNCTION dashboard_unpublish(h TEXT,actor TEXT,app TEXT,expected BIGINT,request TEXT)
 RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.dashboard_app; old_change public.dashboard_change; BEGIN
 IF NOT public.workspace_controlled(h) OR NOT public.dashboard_manager(h,app,actor)
 THEN RAISE EXCEPTION 'dashboard unpublish denied'; END IF;
 PERFORM public.dashboard_lock(h,TRUE);
 SELECT * INTO old_change FROM public.dashboard_change WHERE request_id=request;
 IF FOUND THEN
  IF (old_change.app_id,old_change.actor,old_change.operation,old_change.expected_version)
   IS DISTINCT FROM (app,actor,'unpublish',expected) THEN RAISE EXCEPTION 'dashboard request conflict'; END IF;
  RETURN old_change.result_version;
 END IF;
 SELECT * INTO a FROM public.dashboard_app WHERE id=app AND hub=h FOR UPDATE;
 IF a.version<>expected THEN RAISE EXCEPTION 'dashboard unpublish conflict'; END IF;
 UPDATE public.dashboard_app SET version=version+1,state='unpublished',active_release=NULL,active_review=NULL WHERE id=a.id;
 UPDATE public.publication_hold SET released_at=clock_timestamp(),released_by=session_user
 WHERE ticket='dashboard_active:'||app AND record_id=(SELECT publication_id FROM public.dashboard_release WHERE id=a.active_release);
 INSERT INTO public.dashboard_change VALUES(request,app,actor,'unpublish',NULL,expected,a.version+1,clock_timestamp());
 INSERT INTO public.workspace_event VALUES(replace(gen_random_uuid()::text,'-',''),h,actor,app,
 'dashboard_unpublish',NULL,NULL,clock_timestamp());
 RETURN a.version+1;
END $$;
CREATE FUNCTION dashboard_keep_active_hold() RETURNS TRIGGER LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF starts_with(OLD.ticket,'dashboard_active:') AND (TG_OP='DELETE' OR NEW.released_at IS NOT NULL)
 AND EXISTS(SELECT 1 FROM public.dashboard_app a JOIN public.dashboard_release r ON r.id=a.active_release
 WHERE a.state='active' AND r.publication_id=OLD.record_id AND OLD.ticket='dashboard_active:'||a.id)
 THEN RAISE EXCEPTION 'active dashboard release cannot lose its retention hold'; END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW;
END $$;
CREATE TRIGGER dashboard_active_hold BEFORE UPDATE OR DELETE ON publication_hold
 FOR EACH ROW EXECUTE FUNCTION dashboard_keep_active_hold();
CREATE FUNCTION dashboard_release_get(rid TEXT) RETURNS BYTEA LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.dashboard_release; a public.dashboard_app; caller public.research_identity; body BYTEA; BEGIN
 SELECT * INTO r FROM public.dashboard_release WHERE id=rid;
 SELECT * INTO a FROM public.dashboard_app WHERE id=r.app_id;
 SELECT * INTO caller FROM public.research_identity WHERE login=session_user AND enabled;
 IF r.id IS NULL OR NOT (public.workspace_controlled(a.hub) OR (
  caller.environment=(SELECT environment FROM public.workspace_controller WHERE hub=a.hub)
  AND caller.project=(SELECT project FROM public.workspace_controller WHERE hub=a.hub)
  AND (caller.login=r.author_login OR public.publication_has_capability('review')
   OR public.publication_has_capability('operate'))))
 THEN RAISE EXCEPTION 'dashboard source access denied'; END IF;
 SELECT payload INTO body FROM public.publication_record WHERE id=r.publication_id AND payload IS NOT NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'dashboard source unavailable'; END IF;
 RETURN body;
END $$;
CREATE FUNCTION dashboard_session_bind(h TEXT,sid TEXT,app TEXT,viewer TEXT,bot TEXT,rid TEXT,v BIGINT)
 RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT public.workspace_controlled(h) THEN RAISE EXCEPTION 'dashboard controller denied'; END IF;
 PERFORM public.dashboard_lock(h);
 IF NOT public.dashboard_allowed(h,viewer,app)
 OR NOT EXISTS(SELECT 1 FROM public.dashboard_app a JOIN public.dashboard_viewer b ON b.app_id=a.id
 JOIN public.workspace_session s ON s.username=b.account
 WHERE a.id=app AND a.hub=h AND a.active_release=rid AND a.version=v
 AND b.username=viewer AND b.account=bot AND s.id=sid AND s.hub=h AND s.status='starting')
 THEN RAISE EXCEPTION 'dashboard session binding stale or denied'; END IF;
 INSERT INTO public.dashboard_session VALUES(sid,app,viewer,bot,rid,v);
END $$;
DO $$ DECLARE f RECORD; BEGIN
 FOR f IN SELECT oid::regprocedure AS signature FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND starts_with(proname,'dashboard_') LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
COMMIT;
