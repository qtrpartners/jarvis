"""Standalone completed manifests retain native identity, disclosure and retention."""

import base64
import hashlib
import json
from datetime import UTC, datetime

import psycopg
import pytest
from psycopg.types.json import Jsonb

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import ProjectError, ProjectUnavailable, Search
from jobs.common.research import publication_admin
from jobs.common.research.models import ResearchError
from jobs.common.research.run_history import record, retain
from tests.test_projects.test_publications import publish
from tests.test_projects.test_registry import member
from tests.test_publication.test_native import store
from tests.test_publication.test_retention import owner_source, target_database

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


@pytest.fixture
def completed_run(project):
    f = project
    publication_admin.install_completed_runs(f["owner"])
    for actor in ("alice", "bob", "ops"):
        publication_admin.grant_completed_runs(f["owner"], f["roles"][actor])
    f["owner"].commit()
    uri, manifest = f["run"](mode="bypass")
    retained = record(uri, "active_v1", f["environment"]())
    return f | {"manifest": manifest, "uri": uri, **retained}


def refs(f, actor="alice"):
    return f["service"].page(actor, "test_project", Search(q=f["run_id"], kind="run")).objects


def test_standalone_completed_run_exact_metadata_and_idempotent_registration(completed_run):
    f = completed_run
    reference = refs(f)[0]
    assert reference.id == f["run_id"] and reference.version == f["version"]
    assert record(f["uri"], "active_v1", f["environment"]())["record_id"] == f["record_id"]
    value = f["service"].object("alice", "test_project", "run", reference.id, reference.version)
    assert value.run.record == f["record_id"] and value.run.commit == f["manifest"].code.code_commit
    assert value.related == ()
    assert all(
        word not in value.model_dump_json()
        for word in ("metrics", "parameters", "uri", "source_files")
    )
    with store(f) as native:
        assert native.connection.execute(
            "SELECT has_table_privilege(session_user,'publication_record','INSERT,UPDATE,DELETE')"
        ).fetchone() == (False,)
    assert f["owner"].execute(
        "SELECT NOT EXISTS(SELECT 1 FROM pg_proc p CROSS JOIN LATERAL "
        "aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a "
        "WHERE p.oid='publication_run_put(text,bytea)'::regprocedure "
        "AND a.grantee=0 AND a.privilege_type='EXECUTE')"
    ).fetchone() == (True,)


def test_project_membership_and_published_reader_capability_do_not_share_private_runs(
    completed_run,
):
    f = completed_run
    member(f)
    f["owner"].execute(
        "INSERT INTO publication_capability VALUES(%s,'read_published')", (f["roles"]["bob"],)
    )
    f["owner"].commit()
    assert refs(f, "bob") == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].object("bob", "test_project", "run", f["run_id"], f["version"])
    with pytest.raises(ResearchError):
        retain(f["manifest"], "active_v1", f["environment"]("bob"))


@pytest.mark.parametrize(
    "change",
    ["disclosure", "dataset", "identity", "expired", "purged"],
)
def test_current_native_authority_or_retention_denies_old_run_links(completed_run, change):
    f = completed_run
    if change == "disclosure":
        sql = "UPDATE publication_dataset SET allow_report=FALSE"
    elif change == "dataset":
        sql = "UPDATE research_dataset_policy SET restrictions='[\"no_export\"]'"
    elif change == "identity":
        sql = "UPDATE research_identity SET enabled=FALSE WHERE login=%s"
    elif change == "expired":
        sql = (
            "UPDATE publication_record SET expires_at=clock_timestamp()-interval '1 second' "
            "WHERE id=%s"
        )
    else:
        sql = "UPDATE publication_record SET payload=NULL,purged_at=clock_timestamp() WHERE id=%s"
    f["owner"].execute(
        sql,
        (f["roles"]["alice"],)
        if change == "identity"
        else ((f["record_id"],) if change in {"expired", "purged"} else None),
    )
    f["owner"].commit()
    if change != "identity":
        assert refs(f) == ()
    with pytest.raises(ProjectError):
        f["service"].object("alice", "test_project", "run", f["run_id"], f["version"])
    with pytest.raises((ResearchError, AnalysisDenied)):
        retain(f["manifest"], "active_v1", f["environment"]())


def test_only_exact_manifest_reports_are_related_and_stale_bundle_versions_stay_distinct(
    completed_run,
):
    f = completed_run
    report_id, version, _ = publish(f, f["uri"])
    run = f["service"].object("alice", "test_project", "run", f["run_id"], f["version"])
    assert [(r.id, r.version) for r in run.related] == [(report_id, version)]
    report_run = f["service"].object("alice", "test_project", "run", f["run_id"], version)
    assert report_run.related[0].id == report_id and report_run.run is None
    assert len(refs(f)) == 2


@pytest.mark.parametrize("change", ["policy", "metrics", "completion", "operations"])
def test_conflicts_invalid_completion_and_operations_writer_are_rejected(completed_run, change):
    f = completed_run
    manifest = f["manifest"]
    policy = "active_v1"
    if change == "policy":
        policy = "scratch_v1"
    elif change == "metrics":
        manifest = manifest.model_copy(update={"metrics": {"unreviewed": 1.0}})
    elif change == "completion":
        manifest = manifest.model_copy(update={"completed_at": datetime(2999, 1, 1, tzinfo=UTC)})
    if change == "operations":
        # Exercise native SQL independently of the Python identity check.
        value = manifest.model_dump(mode="json")
        value["request"]["actor"] = f["policies"]["ops"].principal
        with store(f, "ops") as native, pytest.raises(ResearchError):
            native._call("SELECT publication_run_put(%s,%s)", (policy, canonical_json(value)))
    else:
        with pytest.raises((ResearchError, ValueError)):
            retain(manifest, policy, f["environment"]())


@pytest.mark.parametrize("change", ["metadata", "payload"])
def test_modified_native_manifest_or_index_metadata_cannot_be_opened(completed_run, change):
    f = completed_run
    value = f["manifest"].model_dump(mode="json")
    value["metrics"] = {"altered": 1.0}
    raw = canonical_json(value)
    if change == "metadata":
        f["owner"].execute(
            "UPDATE publication_record SET metadata=%s WHERE id=%s",
            (Jsonb({"manifest": value}), f["record_id"]),
        )
        version = f["version"]
    else:
        version = hashlib.sha256(raw).hexdigest()
        f["owner"].execute(
            "UPDATE publication_record SET payload=%s,sha256=%s WHERE id=%s",
            (raw, version, f["record_id"]),
        )
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].object("alice", "test_project", "run", f["run_id"], version)


def test_registration_checks_success_marker_and_actual_outputs_before_write(completed_run):
    from jobs.common import storage

    f = completed_run
    output = f["manifest"].outputs[0]
    fs, path = storage._fs_and_path(output.uri)
    with fs.open(path, "wb") as stream:
        stream.write(b"changed output")
    with pytest.raises(ResearchError):
        record(f["uri"], "active_v1", f["environment"]())
    # Existing retained manifest remains exact and independent of mutable storage.
    assert f["service"].object("alice", "test_project", "run", f["run_id"], f["version"])


def test_completed_runs_are_in_native_backup_and_restore_requires_additive_schema(completed_run):
    f = completed_run
    backup = publication_admin.snapshot(f["owner"], "dev", "test_project")
    table = backup["tables"]["publication_record"]
    row = next(r for r in table["rows"] if r[0] == f["record_id"])
    value = dict(zip(table["columns"], row, strict=True))
    assert value["kind"] == "run" and value["logical_key"] == f["run_id"]
    assert json.loads(base64.b64decode(value["payload"])) == f["manifest"].model_dump(mode="json")


def test_native_completed_manifest_survives_independent_publication_restore(
    completed_run, tmp_path
):
    f = completed_run
    destination = tmp_path / "publication-backup.json"
    backup = publication_admin.backup(owner_source(f), f["env"], "dev", "test_project", destination)
    with target_database(f) as target:
        with publication_admin.owner(target, f["env"]) as connection:
            publication_admin.install_completed_runs(connection)
        publication_admin.restore(
            target, f["env"], "dev", "test_project", destination, backup["sha256"]
        )
        with publication_admin.owner(target, f["env"]) as connection:
            row = connection.execute(
                "SELECT sha256,payload FROM publication_record WHERE id=%s", (f["record_id"],)
            ).fetchone()
            assert row[0] == f["version"]
            assert json.loads(bytes(row[1])) == f["manifest"].model_dump(mode="json")


def test_repeated_migration_rolls_back_without_damaging_live_run_contract(completed_run):
    f = completed_run
    with pytest.raises(psycopg.Error):
        publication_admin.install_completed_runs(f["owner"])
    f["owner"].commit()
    assert refs(f)[0].version == f["version"]
    assert f["owner"].execute(
        "SELECT has_function_privilege(%s,'publication_run_put(text,bytea)','EXECUTE')",
        (f["controller_login"],),
    ).fetchone() == (False,)


def test_concurrent_retries_reuse_one_immutable_record(completed_run):
    from concurrent.futures import ThreadPoolExecutor

    f = completed_run
    with ThreadPoolExecutor(max_workers=2) as pool:
        values = list(
            pool.map(lambda _: record(f["uri"], "active_v1", f["environment"]()), range(2))
        )
    assert {v["record_id"] for v in values} == {f["record_id"]}


@pytest.mark.parametrize(
    "change", ["actor", "environment", "outputs", "fractional_bytes", "disclosure"]
)
def test_native_function_rechecks_contract_and_disclosure_without_python_guard(
    completed_run, change
):
    f = completed_run
    value = f["manifest"].model_dump(mode="json")
    if change == "actor":
        value["request"]["actor"] = "bob"
    elif change == "environment":
        value["request"]["environment"] = "stage"
    elif change == "outputs":
        value["outputs"] = []
    elif change == "fractional_bytes":
        value["outputs"][0]["bytes"] = 1.5
    else:
        f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
        f["owner"].commit()
    with store(f) as native, pytest.raises(ResearchError):
        native._call("SELECT publication_run_put(%s,%s)", ("active_v1", canonical_json(value)))


def test_cli_records_the_verified_manifest_using_existing_research_context(
    completed_run, monkeypatch
):
    from typer.testing import CliRunner

    from ctl.research import cli

    f = completed_run
    monkeypatch.setattr(cli, "config", lambda: f["environment"]())
    result = CliRunner().invoke(cli.app, ["record-run", f["uri"], "--policy", "active_v1"])
    assert result.exit_code == 0, result.exception
    assert json.loads(result.stdout)["record_id"] == f["record_id"]


def test_revoke_after_retained_manifest_verification_denies_inspection(completed_run, monkeypatch):
    from jobs.common.projects.runs import Runs

    f = completed_run
    original = Runs.verified

    def verified(self, selected):
        manifest = original(self, selected)
        f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
        f["owner"].commit()
        return manifest

    monkeypatch.setattr(Runs, "verified", verified)
    with pytest.raises(ProjectUnavailable):
        f["service"].object("alice", "test_project", "run", f["run_id"], f["version"])


def test_registration_execute_can_be_revoked_without_changing_existing_read_authority(
    completed_run,
):
    f = completed_run
    publication_admin.grant_completed_runs(f["owner"], f["roles"]["alice"], enabled=False)
    f["owner"].commit()
    with pytest.raises(ResearchError):
        retain(f["manifest"], "active_v1", f["environment"]())
    assert refs(f)[0].version == f["version"]
