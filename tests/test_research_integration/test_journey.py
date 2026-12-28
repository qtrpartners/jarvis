"""One native SQL journey joins real editor, worker, catalog and recovery identities.

This is development integration, not native cloud, MLflow or dashboard acceptance.
No provider, HTTP transport, data access, publication or report implementation is mocked.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import httpx
import nbformat
import pytest
import uvicorn
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient
from psycopg.conninfo import make_conninfo

from jobs.common.analysis import AnalysisDenied
from jobs.common.config import get_settings
from jobs.common.lineage import Outbox, Policy, replay
from jobs.common.research.api import prepare
from jobs.common.research.catalog import resolve
from jobs.common.research.project import check_notebooks
from jobs.common.research.reports import (
    download_report,
    prepare_report,
    publish_report,
    reproduce_report,
    review_report,
)
from jobs.common.research.runner import evaluate
from services.lineage.server import Store, create_app, digest
from tests.test_publication.test_native import spec, store

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def editor_metrics(project, environment, directory):
    """Execute each actual maintained notebook in an independent interpreter."""
    check_notebooks(project)
    kernel = directory / "kernels" / "rex008"
    kernel.mkdir(parents=True)
    (kernel / "kernel.json").write_text(
        json.dumps(
            {
                "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                "display_name": "Owned native integration fixture",
                "language": "python",
            }
        )
    )
    manager = KernelManager(
        kernel_name="rex008",
        kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernel.parent)]),
    )
    document = nbformat.read(project / "notebooks/jupyter/study.ipynb", as_version=4)
    # In-memory observation only; source and incidental outputs are never rewritten.
    document.cells.append(
        nbformat.v4.new_code_cell("import json\nprint(json.dumps(metrics, sort_keys=True))")
    )
    try:
        executed = NotebookClient(document, km=manager, timeout=60).execute(
            cwd=str(project), env=os.environ | environment
        )
        jupyter = json.loads(executed.cells[-1].outputs[0].text)
    finally:
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)
    path = project / "notebooks/marimo/study.py"
    subprocess.run(
        [sys.executable, "-m", "marimo", "check", "--strict", str(path)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    marimo = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json,runpy,sys; "
            "print(json.dumps(dict(runpy.run_path(sys.argv[1])['app'].run()[1])['metrics']))",
            str(path),
        ],
        cwd=project,
        env=os.environ | environment,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert marimo.returncode == 0, "native Marimo execution failed"
    check_notebooks(project)
    return jupyter, json.loads(marimo.stdout.strip().splitlines()[-1])


@contextmanager
def live_lineage(listener, f, policy, credential):
    # Only the test's protected setup process has owner credentials. Research
    # subprocesses keep the existing distinct reader/auditor/individual logins.
    database = Store(make_conninfo(dbname=f["database"], **f["params"]))
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(database, policy, credential, worker=False),
            log_level="error",
            access_log=False,
        )
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline and thread.is_alive():
            time.sleep(0.05)
        assert server.started, "owned lineage HTTP service did not start"
        yield database
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive(), "owned lineage HTTP service did not stop"


def test_notebooks_batch_lineage_cache_and_recovery_share_one_identity(
    publication, monkeypatch, tmp_path
):
    f = publication
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        policy = Policy(
            environment="dev",
            endpoint="http://127.0.0.1:" + str(listener.getsockname()[1]),
            outbox_uri=(tmp_path / "lineage-journal").as_uri(),
        )
        credential = "owned-synthetic-integration-only"
        monkeypatch.setenv("RP_LINEAGE_CONFIG", policy.model_dump_json())
        monkeypatch.setenv("RP_LINEAGE_DEV_TOKEN", credential)
        environment = f["environment"]()
        for key, value in environment.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        source_before = {
            p.relative_to(f["project"]).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (f["project"] / "notebooks").rglob("*")
            if p.is_file()
        }
        jupyter, marimo = editor_metrics(f["project"], environment, tmp_path)
        assert jupyter == marimo
        # Preview may populate the deterministic cache. The batch must still
        # execute the maintained code when an explicit bypass is requested.
        uri, manifest = f["run"](mode="bypass")
        assert manifest.metrics == jupyter and manifest.result_cache.state == "bypass"
        resolved = resolve(uri)
        assert resolved["run_id"] == manifest.request.run_id
        assert {(p["dataset"], p["snapshot_id"], p["checksum"]) for p in resolved["inputs"]} == {
            (p.dataset, p.snapshot_id, p.checksum) for p in manifest.inputs
        }
        _, cached = f["run"]()
        _, hit = f["run"]()
        assert hit.result_cache.state == "hit"
        assert cached.result_cache.record_id == hit.result_cache.record_id
        assert cached.metrics == hit.metrics == manifest.metrics
        marker = json.loads(Path(uri.removesuffix("run-manifest.json"), "_SUCCESS").read_bytes())
        assert marker["lineage"]["state"] == "journalled"
        event = marker["lineage"]["event"]
        assert event["run"]["facets"]["jarvis_provenance"]["run_manifest_uri"] == uri
        assert {
            (x["name"], x["facets"]["jarvis_provenance"]["snapshot_id"]) for x in event["inputs"]
        } == {(p.dataset, p.snapshot_id) for p in manifest.inputs}
        assert replay(policy)["pending"] >= 1  # Real refused connection, no mock transport.
        journal = Outbox(policy)
        event_count = len(journal.keys())
        with live_lineage(listener, f, policy, credential) as sink:
            headers = {"Authorization": "Bearer " + credential}
            with httpx.Client(trust_env=False, timeout=5) as http:
                assert http.get(policy.endpoint + "/health").status_code == 401
                assert http.get(policy.endpoint + "/health", headers=headers).status_code == 200
                delivered = replay(policy)
                assert delivered["delivered"] == event_count and delivered["pending"] == 0
                run_key = digest(
                    [event["job"]["namespace"], event["job"]["name"], event["run"]["runId"]]
                )
                graph = http.get(
                    policy.endpoint + "/api/v1/graph/" + run_key, headers=headers
                ).json()
                assert {x["name"] for x in graph["edges"] if x["direction"] == "input"} == {
                    p.dataset for p in manifest.inputs
                }
                assert replay(policy)["delivered"] == 0
                assert replay(policy, force=True)["delivered"] == event_count
                assert sink.graph(run_key) == graph
        draft = prepare_report(uri, f["project"], spec(f), "active_v1", environment)
        review = review_report(draft, "published_v1", env=f["environment"]("ops"))
        report = publish_report(review["review_id"], environment)
        download = download_report(report, f["downloads"] / "joined", environment)
        with store(f) as author:
            scratch = author.put(
                "scratch",
                "scratch_v1",
                {"purpose": "joined_hold"},
                producer=manifest.request.run_id,
            )
        with store(f, "ops") as operator:
            operator.hold(report, "joined_recovery")
            assert operator.purge(report, dry_run=False) == "retained_by_policy"
            operator.hold(scratch, "joined_recovery")
            assert operator.purge(scratch, dry_run=False) == "legal_hold"
        with store(f, "bob") as bob, pytest.raises(AnalysisDenied):
            bob.get(report)
        source_after = {
            p.relative_to(f["project"]).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (f["project"] / "notebooks").rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }
        assert source_after == source_before
        f["publish_snapshot"](
            "ohlcv_hourly",
            manifest.request.run_date,
            "bars2",
            f["bars"]("bars2", True),
            datetime(2026, 12, 21, 0, 1, tzinfo=UTC),
        )
        corrected = prepare(
            f["project"],
            manifest.request.run_date,
            image_digest=manifest.request.image_digest,
            seed=17,
            cache_mode="use",
            known_at=datetime(2026, 12, 21, 1, tzinfo=UTC),
            mode="restatement",
        )
        correction = {}
        changed = evaluate(
            corrected, f["project"], manifest.code, cache_receipt=correction, env=environment
        )
        assert correction["state"] == "miss" and correction["key"] != hit.result_cache.key
        assert changed != manifest.metrics
        shutil.rmtree(f["project"])
        # Lose the original output tree too: retained database publication is
        # the recovery authority, rather than an overlooked local copy.
        shutil.rmtree(Path(uri).parents[2])
        recovered = tmp_path / "recovered"
        proof = reproduce_report(report, recovered, env=environment)
        assert proof["html_pdf_byte_identical"] and proof["metrics_recomputed"]
        assert proof["run_id"] == manifest.request.run_id
        if location := os.environ.get("JARVIS_REX008_EVIDENCE_DIRECTORY"):
            evidence = {
                "schema_version": 1,
                "scope": "native_postgresql_local",
                "provider_acceptance": False,
                "same_source_notebooks_and_worker": True,
                "catalog_lineage_manifest_input_identities_match": True,
                "lineage_http_authentication_and_outage_replay": True,
                "lineage_replay_without_duplicate_edges": True,
                "lineage_events": event_count,
                "explicit_bypass_and_deterministic_hit": True,
                "correction_miss_original_pins_reproduce": True,
                "independent_review_and_peer_denial": True,
                "legal_hold_denies_purge": True,
                "workspace_and_local_outputs_removed": True,
                "html_pdf_byte_identical_and_metrics_recomputed": True,
                "run_id": manifest.request.run_id,
                "code_tree_hash": manifest.request.code_tree_hash,
                "dependency_lock_hash": manifest.request.dependency_lock_hash,
                "runtime_hash": manifest.runtime_hash,
                "source_file_count": len(manifest.code.source_files),
                "report_files": len(download["files"]),
                "remaining_gates": [
                    "native_providers",
                    "tracking",
                    "tenancy",
                    "dashboard_pilot",
                    "owner_acceptance",
                ],
            }
            directory = Path(location)
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            (directory / "joined-journey.json").write_text(json.dumps(evidence, indent=2) + "\n")
