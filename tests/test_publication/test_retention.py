"""Verified restore, legal holds, reference closure and immutable tombstones."""

import json
import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from jobs.common.research import publication_admin as admin
from jobs.common.research.models import ResearchError
from jobs.common.research.publication_models import RetentionPolicy
from jobs.common.research.publication_store import PublicationStore
from tests.test_publication.test_native import spec, store

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def owner_source(f, database=None):
    return f["policies"]["alice"].governance.authority.model_copy(
        update={
            "user": "postgres",
            "credential_env": "REX004_ADMIN",
            "database": database or f["database"],
        }
    )


@contextmanager
def target_database(f):
    name = f["database"] + "_restore"
    f["admin"].execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        with psycopg.connect(**f["params"], dbname=name) as target:
            from pathlib import Path

            target.execute(Path("jobs/common/research/governance-schema.sql").read_text())
            target.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            admin.install(target)
            for table in (
                "research_identity",
                "research_dataset_policy",
                "research_dataset_grant",
                "research_approval",
            ):
                for row in (
                    f["owner"]
                    .execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table)))
                    .fetchall()
                ):
                    target.execute(
                        sql.SQL("INSERT INTO {} VALUES ({})").format(
                            sql.Identifier(table), sql.SQL(",").join(sql.Placeholder() for _ in row)
                        ),
                        row,
                    )
            for role in f["roles"].values():
                target.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role))
                )
            for actor in ("alice", "bob", "ops"):
                who = sql.Identifier(f["roles"][actor])
                target.execute(
                    sql.SQL(
                        "GRANT SELECT ON research_identity,research_dataset_policy,"
                        "research_dataset_grant,research_approval,research_observation TO {}"
                    ).format(who)
                )
                target.execute(
                    sql.SQL(
                        "GRANT INSERT ON research_governance_event,research_observation TO {}"
                    ).format(who)
                )
                admin.grant_runtime(target, f["roles"][actor])
            target.commit()
        yield owner_source(f, name)
    finally:
        f["admin"].execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def test_expiry_requires_independent_restore_and_honors_legal_hold(publication, tmp_path):
    f = publication
    with store(f) as author:
        identifier = author.put(
            "scratch", "scratch_v1", {"label": "scratch_case"}, producer="0" * 32
        )
        with pytest.raises(ResearchError):
            author.purge(identifier, dry_run=False)
    with store(f, "ops") as operator:
        assert operator.purge(identifier) == "recovery_unverified"
    path = tmp_path / "backup.json"
    receipt = admin.backup(owner_source(f), f["env"], "dev", "test_project", path)
    with pytest.raises(ResearchError, match="independent restored database"):
        admin.certify_recovery(
            owner_source(f),
            owner_source(f),
            f["env"],
            "dev",
            "test_project",
            path,
            receipt["sha256"],
        )
    with target_database(f) as target:
        proof = admin.restore(target, f["env"], "dev", "test_project", path, receipt["sha256"])
        assert proof["row_security_preserved"] and proof["restored_digest"] == receipt["sha256"]
        certificate = admin.certify_recovery(
            owner_source(f), target, f["env"], "dev", "test_project", path, receipt["sha256"]
        )
        assert certificate["certified_records"] == 1
        with store(f, "ops") as operator:
            operator.hold(identifier, "legal_case_1")
            assert operator.purge(identifier, dry_run=False) == "legal_hold"
            operator.hold(identifier, "legal_case_1", release=True)
            assert operator.purge(identifier) == "eligible"
            assert operator.purge(identifier, dry_run=False) == "purged"
        with store(f) as author:
            tombstone = author.get(identifier)
            assert tombstone["payload"] is None and tombstone["sha256"]
            assert tombstone["metadata"]["label"] == "scratch_case"
        policy = f["policies"]["alice"].model_copy(
            update={
                "governance": f["policies"]["alice"].governance.model_copy(
                    update={
                        "authority": f["policies"]["alice"].governance.authority.model_copy(
                            update={"database": target.database}
                        )
                    }
                )
            }
        )
        with PublicationStore(policy, f["environment"]()) as recovered:
            assert recovered.get(identifier)["value"] == {"label": "scratch_case"}
        if evidence := os.environ.get("JARVIS_REX005_EVIDENCE_DIRECTORY"):
            destination = Path(evidence) / "synthetic-retention-recovery.json"
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            destination.write_text(
                json.dumps(
                    {
                        "fixture": "synthetic_only",
                        "backup": receipt,
                        "restore": proof,
                        "certificate": certificate,
                        "recovered_after_source_purge": True,
                        "legal_hold_denied_purge": True,
                        "tombstone_sha256": tombstone["sha256"],
                    },
                    indent=2,
                )
                + "\n"
            )


def test_backup_tampering_wrong_scope_nonempty_restore_and_runtime_owner_denied(
    publication, tmp_path
):
    f = publication
    with store(f) as author:
        author.put("scratch", "scratch_v1", {"label": "backup_case"}, producer="0" * 32)
    path = tmp_path / "backup.json"
    receipt = admin.backup(owner_source(f), f["env"], "dev", "test_project", path)
    with pytest.raises(ResearchError, match="schema owner"):
        admin.backup(
            f["policies"]["alice"].governance.authority,
            f["environment"](),
            "dev",
            "test_project",
            tmp_path / "denied.json",
        )
    with target_database(f) as target:
        with pytest.raises(ResearchError, match="environment/project"):
            admin.restore(target, f["env"], "dev", "foreign", path, receipt["sha256"])
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(ResearchError, match="trusted checksum"):
            admin.restore(target, f["env"], "dev", "test_project", path, receipt["sha256"])
        path.write_bytes(original)
        admin.restore(target, f["env"], "dev", "test_project", path, receipt["sha256"])
        with pytest.raises(ResearchError, match="must be empty"):
            admin.restore(target, f["env"], "dev", "test_project", path, receipt["sha256"])


def test_published_reference_closure_and_policy_versions_cannot_be_weakened(publication):
    from jobs.common.research.reports import prepare_report, publish_report, review_report

    f = publication
    policy = RetentionPolicy(
        id="cache_short_v1",
        environment="dev",
        project="test_project",
        lifecycle="active",
        minimum_seconds=0,
        expiry_seconds=0,
        delete_enabled=True,
        approved_by="synthetic_owner",
    )
    admin.provision_policy(f["owner"], policy)
    with pytest.raises(ResearchError, match="cannot be replaced"):
        admin.provision_policy(f["owner"], policy.model_copy(update={"minimum_seconds": 1}))
    path = f["project"] / "research.toml"
    path.write_text(path.read_text().replace('policy = "active_v1"', 'policy = "cache_short_v1"'))
    import subprocess

    subprocess.run(
        ["git", "-C", str(f["project"]), "add", "research.toml"], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(f["project"]), "commit", "-m", "Use an expiring synthetic cache policy"],
        check=True,
        capture_output=True,
    )
    f["owner"].commit()
    uri, manifest = f["run"]()
    draft = prepare_report(uri, f["project"], spec(f), "active_v1", f["environment"]())
    reviewed = review_report(draft, "regulated_v1", env=f["environment"]("ops"))
    report = publish_report(reviewed["review_id"], f["environment"]())
    with store(f, "ops") as operator:
        assert operator.purge(manifest.result_cache.record_id) == "referenced"
        operator.hold(report, "regulated_case_1")
        assert operator.purge(manifest.result_cache.record_id) == "legal_hold"
        operator.hold(report, "regulated_case_1", release=True)
        assert operator.purge(report, dry_run=False) == "retained_by_policy"
        assert operator.get(report)["lifecycle"] == "regulated"


def test_sealed_review_copy_requires_its_exact_restored_hash_before_expiry(publication, tmp_path):
    from jobs.common.research.reports import prepare_report, publish_report, review_report

    f = publication
    admin.provision_policy(
        f["owner"],
        RetentionPolicy(
            id="published_expiring_v1",
            environment="dev",
            project="test_project",
            lifecycle="published",
            minimum_seconds=0,
            expiry_seconds=0,
            delete_enabled=True,
            approved_by="synthetic_owner",
        ),
    )
    f["owner"].commit()
    uri, _ = f["run"]()
    draft = prepare_report(uri, f["project"], spec(f), "active_v1", f["environment"]())
    reviewed = review_report(draft, "published_expiring_v1", env=f["environment"]("ops"))
    report = publish_report(reviewed["review_id"], f["environment"]())
    path = tmp_path / "initial.json"
    receipt = admin.backup(owner_source(f), f["env"], "dev", "test_project", path)
    with target_database(f) as target:
        admin.restore(target, f["env"], "dev", "test_project", path, receipt["sha256"])
        admin.certify_recovery(
            owner_source(f), target, f["env"], "dev", "test_project", path, receipt["sha256"]
        )
    with store(f, "ops") as operator:
        assert operator.purge(draft) == "retained_by_policy"
        assert operator.purge(report, dry_run=False) == "purged"
    assert f["owner"].execute(
        "SELECT payload IS NOT NULL FROM publication_review WHERE id=%s", (reviewed["review_id"],)
    ).fetchone() == (True,)
    f["owner"].commit()
    # A new approval after the backup must never be deleted using the old proof.
    review_report(draft, "published_v1", env=f["environment"]("ops"))
    # Only the disposable fixture owner fast-forwards the draft's expiry.
    f["owner"].execute(
        "UPDATE publication_record SET expires_at=clock_timestamp()-interval '1 second' "
        "WHERE id=%s",
        (draft,),
    )
    f["owner"].commit()
    with store(f, "ops") as operator:
        assert operator.purge(draft) == "recovery_unverified"
    path = tmp_path / "complete.json"
    receipt = admin.backup(owner_source(f), f["env"], "dev", "test_project", path)
    with target_database(f) as target:
        admin.restore(target, f["env"], "dev", "test_project", path, receipt["sha256"])
        admin.certify_recovery(
            owner_source(f), target, f["env"], "dev", "test_project", path, receipt["sha256"]
        )
    with store(f, "ops") as operator:
        assert operator.purge(draft, dry_run=False) == "purged"
        tombstone = operator.get(draft)
        assert "manifest" not in tombstone["metadata"] and "spec" not in tombstone["metadata"]
        assert tombstone["metadata"]["run_provenance"]["run_id"]
        assert "manifest" not in operator.get(report)["metadata"]
    rows = (
        f["owner"]
        .execute(
            "SELECT payload,purged_at,sha256,sealed_at FROM publication_review WHERE draft_id=%s",
            (draft,),
        )
        .fetchall()
    )
    assert len(rows) == 2 and all(row[0] is None and all(row[1:]) for row in rows)
