"""A previous client pass cannot substitute a different source, gate or cleanup."""

import copy
import hashlib
import json

import pytest

import execute_candidate as runner


@pytest.mark.parametrize("fault", [None, "hash", "source", "cleanup", "clients", "seconds", "report_pass", "partial_window", "observer", "pid", "module", "traversal", "symlink"])
def test_retained_firefox_requires_exact_full_pass_and_loaded_subject(tmp_path, fault):
    manifest = copy.deepcopy(json.loads((runner.ROOT / "candidate-manifest.json").read_text()))
    artifacts = [
        ("previous_execution_path", "previous_execution_sha256"),
        ("qualified_firefox_report_path", "qualified_firefox_report_sha256"),
        ("qualified_firefox_after_proof_path", "qualified_firefox_after_proof_sha256"),
    ]
    for path_key, hash_key in artifacts:
        source = runner.ROOT.parent / manifest[path_key]
        target = tmp_path / manifest[path_key]
        target.parent.mkdir(parents=True, exist_ok=True)
        value = json.loads(source.read_text())
        if path_key == "previous_execution_path":
            if fault == "source":
                value["controller_revision"] = "0" * 40
            elif fault == "cleanup":
                value["cleanup_verified"] = False
            elif fault == "clients":
                value["qualified_clients"] = []
            elif fault == "seconds":
                value["aggregate_conservative_seconds"] = 7675
        elif path_key == "qualified_firefox_report_path":
            if fault == "report_pass":
                value["qualified_client_slice"] = False
            elif fault == "partial_window":
                value["phase_budget_seconds"] = 399
            elif fault == "observer":
                value["group_revocation"]["native_state_receipt_seconds"] = 5.001
        else:
            if fault == "pid":
                value["pid"] += 1
            elif fault == "module":
                value["modules"]["jobs.common.dashboard.store"] = "0" * 64
        target.write_text(json.dumps(value))
        manifest[hash_key] = hashlib.sha256(target.read_bytes()).hexdigest()
    if fault == "hash":
        manifest["qualified_firefox_report_sha256"] = "0" * 64
    elif fault == "traversal":
        manifest["previous_execution_path"] = "../outside.json"
    elif fault == "symlink":
        target = tmp_path / manifest["qualified_firefox_report_path"]
        renamed = target.with_suffix(".original")
        target.rename(renamed)
        target.symlink_to(renamed)
    if fault:
        with pytest.raises((AssertionError, RuntimeError)):
            runner.verify_prior_firefox(manifest, tmp_path)
    else:
        result = runner.verify_prior_firefox(manifest, tmp_path)
        assert result["qualified_client_slice"] is True
        assert result["new_run_client_order"] == ["chrome"]
