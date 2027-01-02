"""Native reviewed-run discovery, exact artifact delivery and current authority."""

import base64
import hashlib
import json

import pytest

from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import ProjectError, ProjectUnavailable, Search
from jobs.common.projects.publications import Publications
from jobs.common.research.publication_models import ReportSpec
from jobs.common.research.reports import get_report, prepare_report, publish_report, review_report
from tests.test_projects.test_registry import member

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def publish(f, uri, title=None):
    spec = ReportSpec.model_validate_json((f["project"] / "report.json").read_bytes())
    if title is not None:
        spec = spec.model_copy(update={"title": title})
    draft = prepare_report(uri, f["project"], spec, "active_v1", f["environment"]())
    review = review_report(draft, "published_v1", env=f["environment"]("ops"))
    report_id = publish_report(review["review_id"], env=f["environment"]())
    record, _, _, files = get_report(report_id, f["environment"]())
    return report_id, record["sha256"], files


@pytest.fixture
def published(project):
    f = project
    uri, manifest = f["run"](mode="bypass")
    report_id, version, files = publish(f, uri)
    return f | {
        "uri": uri,
        "manifest": manifest,
        "report_id": report_id,
        "version": version,
        "files": files,
        "run_id": manifest.request.run_id,
    }


def discovered(f, actor="alice"):
    return f["service"].page(actor, "test_project", Search(q=f["run_id"]))


def test_real_completed_run_related_exact_report_and_bytes(published):
    f, service = published, published["service"]
    references = discovered(f).objects
    assert {r.kind for r in references} == {"run", "report"}
    run = next(r for r in references if r.kind == "run")
    report = next(r for r in references if r.kind == "report")
    assert run.id == f["run_id"] and run.state == "completed"
    assert report.id == f["report_id"] and report.state == "published"
    assert report.version == run.version == f["version"]
    opened = service.object("alice", "test_project", "run", run.id, run.version)
    assert opened.object == run and opened.related == (report,)
    assert service.object("alice", "test_project", "report", report.id, report.version).related == (
        run,
    )
    for format in ("html", "pdf"):
        artifact = service.report("alice", "test_project", report.id, report.version, format)
        assert artifact.body == f["files"]["report." + format]
        assert artifact.sha256 == hashlib.sha256(artifact.body).hexdigest()
    metadata = opened.model_dump_json()
    assert all(
        value not in metadata for value in ("password", "source_profile", "metrics", "outputs")
    )


def test_project_membership_supplies_no_publication_right_and_capability_rechecks(published):
    f, service = published, published["service"]
    member(f)
    assert discovered(f, "bob").objects == ()
    for kind, identifier in (("run", f["run_id"]), ("report", f["report_id"])):
        with pytest.raises(ProjectUnavailable):
            service.object("bob", "test_project", kind, identifier, f["version"])
    with pytest.raises(ProjectUnavailable):
        service.report("bob", "test_project", f["report_id"], f["version"], "html")
    f["owner"].execute(
        "INSERT INTO publication_capability VALUES (%s,'read_published')", (f["roles"]["bob"],)
    )
    f["owner"].commit()
    assert len(discovered(f, "bob").objects) == 2
    assert service.report("bob", "test_project", f["report_id"], f["version"], "html").body
    f["owner"].execute("DELETE FROM publication_capability WHERE login=%s", (f["roles"]["bob"],))
    f["owner"].commit()
    assert discovered(f, "bob").objects == ()
    with pytest.raises(ProjectUnavailable):
        service.report("bob", "test_project", f["report_id"], f["version"], "html")


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM research_dataset_grant WHERE login="
        "(SELECT research_login FROM workspace_user WHERE username='alice')",
        "UPDATE publication_dataset SET allow_report=FALSE",
        "UPDATE research_dataset_policy SET restrictions='[\"no_export\"]'",
        "UPDATE research_dataset_policy SET revision='owner_v2'",
        "UPDATE research_dataset_policy SET classification='restricted'",
    ],
)
def test_source_disclosure_revocation_hides_run_and_report_and_denies_open(published, statement):
    f = published
    assert len(discovered(f).objects) == 2
    f["owner"].execute(statement)
    f["owner"].commit()
    assert discovered(f).objects == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].report("alice", "test_project", f["report_id"], f["version"], "html")


@pytest.mark.parametrize("change", ["expired", "purged"])
def test_expired_or_purged_payload_is_not_discovered_or_opened(published, change):
    f = published
    statement = (
        "expires_at=clock_timestamp()-interval '1 second'"
        if change == "expired"
        else "payload=NULL,purged_at=clock_timestamp()"
    )
    f["owner"].execute(
        "UPDATE publication_record SET " + statement + " WHERE id=%s", (f["report_id"],)
    )
    f["owner"].commit()
    assert discovered(f).objects == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].report("alice", "test_project", f["report_id"], f["version"], "pdf")


def test_distinct_reports_for_same_run_never_substitute_newer_bundle(published):
    f, service = published, published["service"]
    newer_id, newer_version, newer_files = publish(f, f["uri"], "Second exact report")
    assert newer_version != f["version"]
    assert len(discovered(f).objects) == 4
    old = service.object("alice", "test_project", "run", f["run_id"], f["version"])
    assert old.related[0].id == f["report_id"]
    newer = service.object("alice", "test_project", "run", f["run_id"], newer_version)
    assert newer.related[0].id == newer_id
    assert (
        service.report("alice", "test_project", newer_id, newer_version, "html").body
        == newer_files["report.html"]
    )
    with pytest.raises(ProjectUnavailable):
        service.report("alice", "test_project", f["report_id"], newer_version, "html")
    f["owner"].execute(
        "UPDATE publication_record SET payload=NULL,purged_at=clock_timestamp() WHERE id=%s",
        (f["report_id"],),
    )
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        service.object("alice", "test_project", "run", f["run_id"], f["version"])
    assert service.object("alice", "test_project", "run", f["run_id"], newer_version)


@pytest.mark.parametrize("scope", ["publication", "project"])
def test_revoke_during_verification_denies_artifact_before_delivery(published, monkeypatch, scope):
    f = published
    original = Publications.verified

    def verified(self, *args):
        result = original(self, *args)
        f["owner"].execute(
            "UPDATE publication_dataset SET allow_report=FALSE"
            if scope == "publication"
            else "UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')"
        )
        f["owner"].commit()
        return result

    monkeypatch.setattr(Publications, "verified", verified)
    with pytest.raises(ProjectUnavailable):
        f["service"].report("alice", "test_project", f["report_id"], f["version"], "html")


@pytest.mark.parametrize("change", ["html", "source", "completion", "scope"])
def test_corrupt_bundle_or_manifest_cannot_be_delivered(published, change):
    f = published
    payload = (
        f["owner"]
        .execute("SELECT payload FROM publication_record WHERE id=%s", (f["report_id"],))
        .fetchone()[0]
    )
    value = json.loads(bytes(payload))
    if change == "html":
        value["html"] = base64.b64encode(b"<script>unreviewed()</script>").decode()
    elif change == "source":
        name = next(iter(value["draft"]["source"]))
        value["draft"]["source"][name] = base64.b64encode(b"changed = True\n").decode()
        value["publication"]["draft_sha256"] = hashlib.sha256(
            canonical_json(value["draft"])
        ).hexdigest()
    elif change == "completion":
        value["draft"]["manifest"]["completed_at"] = "2000-01-01T00:00:00+00:00"
    else:
        value["draft"]["author_login"] = f["roles"]["bob"]
        value["publication"]["draft_sha256"] = hashlib.sha256(
            canonical_json(value["draft"])
        ).hexdigest()
    raw = canonical_json(value)
    version = hashlib.sha256(raw).hexdigest()
    f["owner"].execute(
        "UPDATE publication_record SET payload=%s,sha256=%s WHERE id=%s",
        (raw, version, f["report_id"]),
    )
    f["owner"].commit()
    with pytest.raises(ProjectError, match="unavailable"):
        f["service"].report("alice", "test_project", f["report_id"], version, "html")


def test_only_bound_individual_authority_secret_and_native_role_are_used(published, monkeypatch):
    from jobs.common.projects import publications

    f = published
    user = f["workspace_users"]["alice"]
    source = user.analysis.governance.authority
    calls = []

    def fetch(provider, reference, env):
        calls.append((provider, reference))
        return f["env"][source.credential_env]

    monkeypatch.setattr(publications, "fetch_secret", fetch)
    config = f["config"].model_copy(update={"secret_provider": "gcp"})
    environment = f["controller_env"] | {
        source.credential_env: '{"password":"wrong-ambient-value"}'
    }
    with Publications(config, user, environment) as native:
        assert (
            native.store.connection.execute("SELECT session_user").fetchone()[0]
            == f["roles"]["alice"]
        )
        assert set(native.store.env) == {"RP_ENV", source.credential_env}
        assert native.candidates(f["run_id"])
    assert calls == [("gcp", user.secret_refs[source.credential_env])]


def test_publication_outage_fails_search_closed_and_preserves_dataset_exact_open(published):
    from psycopg import sql

    f = published
    dataset = next(
        r for r in f["service"].page("alice", "test_project").objects if r.kind == "dataset"
    )
    f["owner"].execute(
        sql.SQL("REVOKE SELECT ON publication_record FROM {}").format(
            sql.Identifier(f["roles"]["alice"])
        )
    )
    f["owner"].commit()
    with pytest.raises(ProjectError, match="unavailable"):
        discovered(f)
    with pytest.raises(ProjectError, match="unavailable"):
        f["service"].report("alice", "test_project", f["report_id"], f["version"], "html")
    assert f["service"].object("alice", "test_project", "dataset", dataset.id, dataset.version)


def test_exact_report_outside_search_window_and_bounded_metadata(published):
    f = published
    f["owner"].execute(
        "INSERT INTO publication_record SELECT md5('bounded-'||n),"
        "environment,project,login,principal,"
        "kind,policy_id,lifecycle,sha256,payload,metadata,inputs,logical_key,"
        "created_at+interval '1 second',retain_until,expires_at,purged_at "
        "FROM publication_record CROSS JOIN generate_series(1,103) n WHERE id=%s",
        (f["report_id"],),
    )
    f["owner"].commit()
    page = discovered(f)
    assert len(page.objects) == 50 and page.truncated
    assert f["service"].object("alice", "test_project", "report", f["report_id"], f["version"])


def test_unpublished_runs_are_not_in_this_publication_adapter(project):
    f = project
    uri, manifest = f["run"](mode="bypass")
    spec = ReportSpec.model_validate_json((f["project"] / "report.json").read_bytes())
    prepare_report(uri, f["project"], spec, "active_v1", f["environment"]())
    assert (
        f["service"].page("alice", "test_project", Search(q=manifest.request.run_id)).objects == ()
    )
