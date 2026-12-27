"""Native grants, exact review, licensed cache reuse and held reference closure."""

import json
import os
import shutil
from pathlib import Path

import psycopg
import pytest

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access.models import DataAccessError
from jobs.common.research.models import ResearchError
from jobs.common.research.publication_models import ReportSpec
from jobs.common.research.publication_store import PublicationStore
from jobs.common.research.reports import (
    download_report,
    prepare_report,
    publish_report,
    reproduce_report,
    review_report,
)
from jobs.common.research.runner import evaluate

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def store(f, actor="alice"):
    return PublicationStore(f["policies"][actor], f["environment"](actor))


def spec(f):
    return ReportSpec.model_validate_json((f["project"] / "report.json").read_bytes())


def test_native_cache_hit_skips_function_but_cannot_skip_source_validation(
    publication, monkeypatch
):
    f = publication
    _, first = f["run"]()
    assert first.result_cache.state == "miss"
    import importlib

    original = importlib.import_module

    def no_recompute(name, *args, **kwargs):
        if name == first.request.entrypoint.split(":")[0]:
            raise AssertionError("cache hit recomputed the function")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", no_recompute)
    receipt = {}
    result = evaluate(
        f["request"](), f["project"], first.code, cache_receipt=receipt, env=f["environment"]()
    )
    assert result == first.metrics and receipt["state"] == "hit"
    assert receipt["producer_run_id"] == first.request.run_id
    retained_request = f["request"]()
    f["source_admin"].execute("UPDATE derived_bars SET close=close+1 WHERE snapshot_id='bars1'")
    f["source_admin"].commit()
    with pytest.raises(DataAccessError):
        evaluate(retained_request, f["project"], first.code, env=f["environment"]())


def test_cache_isolation_native_immutability_licensing_and_revocation(publication):
    f = publication
    _, first = f["run"]()
    with store(f) as alice:
        record = alice.get(first.result_cache.record_id)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            alice.connection.execute("UPDATE publication_record SET payload=NULL")
        alice.connection.rollback()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            alice.connection.execute("DELETE FROM publication_record")
        alice.connection.rollback()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            alice.connection.execute(
                "INSERT INTO publication_recovery VALUES ('fake','fake','fake','fake',now(),'fake')"
            )
        alice.connection.rollback()
    with store(f, "bob") as bob, pytest.raises(AnalysisDenied):
        bob.get(record["id"])
    f["owner"].execute(
        "UPDATE research_dataset_policy SET restrictions='[\"no_export\"]' "
        "WHERE dataset='ohlcv_hourly'"
    )
    f["owner"].commit()
    with store(f) as alice, pytest.raises(AnalysisDenied):
        alice.get(record["id"])
    f["owner"].execute(
        "UPDATE research_identity SET enabled=FALSE WHERE login=%s", (f["roles"]["alice"],)
    )
    f["owner"].commit()
    with pytest.raises(AnalysisDenied), store(f):
        pass


def test_immutable_reviewed_html_pdf_and_workspace_loss_reproduction(publication, tmp_path):
    f = publication
    uri, manifest = f["run"]()
    draft = prepare_report(uri, f["project"], spec(f), "active_v1", f["environment"]())
    with store(f, "bob") as bob, pytest.raises(AnalysisDenied):
        bob.get(draft)
    with pytest.raises(ResearchError):
        review_report(draft, "published_v1", env=f["environment"]())
    review = review_report(draft, "published_v1", env=f["environment"]("ops"))
    with pytest.raises(ResearchError):
        publish_report(review["review_id"], f["environment"]("bob"))
    report = publish_report(review["review_id"], f["environment"]())
    assert publish_report(review["review_id"], f["environment"]()) == report
    downloaded = download_report(report, f["downloads"] / "report", f["environment"]())
    assert {"report.html", "report.pdf", "run-manifest.json", "source.json"} <= set(
        downloaded["files"]
    )
    assert (f["downloads"] / "report/report.pdf").read_bytes().startswith(b"%PDF-")
    with pytest.raises((ResearchError, FileExistsError)):
        download_report(report, f["downloads"] / "report", f["environment"]())
    shutil.rmtree(f["project"])
    proof = reproduce_report(report, tmp_path / "recovered", env=f["environment"]())
    assert proof["html_pdf_byte_identical"] and proof["metrics_recomputed"]
    assert proof["run_id"] == manifest.request.run_id
    if evidence := os.environ.get("JARVIS_REX005_EVIDENCE_DIRECTORY"):
        destination = Path(evidence) / "synthetic-workspace-recovery"
        destination.mkdir(mode=0o700, parents=True)
        for name in downloaded["files"]:
            shutil.copyfile(f["downloads"] / "report" / name, destination / name)
        (destination / "verification.json").write_text(
            json.dumps(
                {
                    "fixture": "synthetic_only",
                    "download": downloaded,
                    "reproduction": proof,
                    "cache": manifest.result_cache.model_dump(mode="json"),
                },
                indent=2,
            )
            + "\n"
        )


def test_reviewer_revocation_and_unapproved_download_are_denied(publication, tmp_path, monkeypatch):
    f = publication
    uri, _ = f["run"]()
    draft = prepare_report(uri, f["project"], spec(f), "active_v1", f["environment"]())
    review = review_report(draft, "published_v1", env=f["environment"]("ops"))
    f["owner"].execute(
        "UPDATE research_identity SET enabled=FALSE WHERE login=%s", (f["roles"]["ops"],)
    )
    f["owner"].commit()
    with pytest.raises(ResearchError):
        publish_report(review["review_id"], f["environment"]())
    f["owner"].execute(
        "UPDATE research_identity SET enabled=TRUE WHERE login=%s", (f["roles"]["ops"],)
    )
    f["owner"].commit()
    report = publish_report(review["review_id"], f["environment"]())
    short = review_report(draft, "published_v1", ttl_seconds=1, env=f["environment"]("ops"))
    import time

    time.sleep(1.1)
    with pytest.raises(ResearchError):
        publish_report(short["review_id"], f["environment"]())
    with pytest.raises(ResearchError, match="not owner-approved"):
        download_report(report, tmp_path / "unapproved", f["environment"]())
    with pytest.raises(ResearchError, match="not owner-approved"):
        download_report(report, f["downloads"] / ".." / "escaped", f["environment"]())
    f["owner"].execute(
        "UPDATE publication_policy SET download_roots='[\".\"]' WHERE id='published_v1'"
    )
    f["owner"].commit()
    monkeypatch.chdir(f["downloads"])
    with pytest.raises(ResearchError, match="not owner-approved"):
        download_report(report, Path("relative_escape"), f["environment"]())


def test_exact_review_revocation_and_download_failure_cleanup(publication, monkeypatch):
    f = publication
    uri, _ = f["run"]()
    draft = prepare_report(uri, f["project"], spec(f), "active_v1", f["environment"]())
    review = review_report(draft, "published_v1", env=f["environment"]("ops"))
    with store(f, "ops") as reviewer:
        sealed = reviewer._call(
            "SELECT payload FROM publication_review WHERE id=%s", (review["review_id"],)
        )[0]
        import json

        value = json.loads(bytes(sealed))
        value["draft"]["spec"]["title"] = "Changed after approval"
        with pytest.raises(ResearchError):
            reviewer.seal_review(review["review_id"], value)
        reviewer.revoke_review(review["review_id"])
    with pytest.raises(ResearchError):
        publish_report(review["review_id"], f["environment"]())
    fresh = review_report(draft, "published_v1", env=f["environment"]("ops"))
    report = publish_report(fresh["review_id"], f["environment"]())
    original = PublicationStore.get
    calls = 0

    def final_authorization_failure(self, identifier):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ResearchError("simulated final authorization denial")
        return original(self, identifier)

    monkeypatch.setattr(PublicationStore, "get", final_authorization_failure)
    destination = f["downloads"] / "revoked"
    with pytest.raises(ResearchError, match="final authorization"):
        download_report(report, destination, f["environment"]())
    assert not destination.exists()
