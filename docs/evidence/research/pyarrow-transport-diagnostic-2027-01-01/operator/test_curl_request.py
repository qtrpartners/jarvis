import copy
import json
import subprocess
from datetime import timedelta

import pytest

import curl_request
import diagnostic_policy as policy
from test_diagnostic_policy import PLAN, START

REQUEST_ID = "6efb9396-28fe-4a6d-a2b6-44eaeb00351a"


@pytest.fixture
def transport(monkeypatch, tmp_path):
    monkeypatch.setattr(curl_request, "__file__", str(tmp_path / "curl_request.py"))
    monkeypatch.setattr(policy, "verify_admission", lambda *a: None)
    request = policy.requests(PLAN, START)["create-small"]
    admission = tmp_path / "admission.json"
    admission.write_text(json.dumps({"action": "create-small"}))
    monkeypatch.setattr(
        subprocess, "check_output", lambda *a, **k: "sensitive-test-bearer\n"
    )
    evidence = tmp_path / "transactions" / "create-small"
    return request, admission, evidence, tmp_path


def test_curl_single_https_request_without_token_argv_or_retries(
    monkeypatch, transport
):
    request, admission, evidence, root = transport
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        assert argv[:2] == ["/usr/bin/curl", "--disable"]
        assert argv[argv.index("--retry") + 1] == "0"
        assert (
            "--http1.1" in argv
            and "--insecure" not in argv
            and "--location" not in argv
        )
        assert argv[argv.index("--proto") + 1] == "=https"
        assert all("sensitive-test-bearer" not in part for part in argv)
        assert b"Authorization: Bearer sensitive-test-bearer" in kwargs["input"]
        assert kwargs["timeout"] == 125 and kwargs["check"] is False
        assert b"requestId=" in kwargs["input"]
        return subprocess.CompletedProcess(
            argv, 0, b'{"name":"operation"}\n__JARVIS_METRICS__200 100 0.1 0.2 0.3', b""
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert curl_request.send(
        PLAN, request, admission, evidence, request_id=REQUEST_ID
    ) == {"name": "operation"}
    with pytest.raises(FileExistsError):
        curl_request.send(PLAN, request, admission, evidence, request_id=REQUEST_ID)
    assert len(calls) == 1
    assert not any(
        b"sensitive-test-bearer" in p.read_bytes()
        for p in root.rglob("*")
        if p.is_file()
    )


@pytest.mark.parametrize(
    "failure", ["curl-timeout", "controller-timeout", "http-error"]
)
def test_timeout_and_http_failures_latch_no_retry(monkeypatch, transport, failure):
    request, admission, evidence, root = transport
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if failure == "controller-timeout":
            raise subprocess.TimeoutExpired(argv, 125)
        return subprocess.CompletedProcess(
            argv,
            28 if failure == "curl-timeout" else 0,
            b"{}\n__JARVIS_METRICS__"
            + (b"000" if failure == "curl-timeout" else b"403")
            + b" 100 0.1 0.2 120",
            b"",
        )

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(RuntimeError):
        curl_request.send(PLAN, request, admission, evidence, request_id=REQUEST_ID)
    assert len(calls) == 1
    assert json.loads((root / "FORWARD-FAILURE.json").read_text())["no_retry"] is True
    assert (evidence / "intent.json").exists() and (evidence / "result.json").exists()


def test_bad_request_id_and_evidence_path_make_no_auth_or_network_call(
    monkeypatch, transport
):
    request, admission, evidence, root = transport
    monkeypatch.setattr(
        subprocess, "check_output", lambda *a, **k: pytest.fail("must not authenticate")
    )
    with pytest.raises(ValueError):
        curl_request.send(
            PLAN,
            request,
            admission,
            evidence,
            request_id="00000000-0000-0000-0000-000000000000",
        )
    with pytest.raises(ValueError):
        curl_request.send(
            PLAN, request, admission, root / "wrong", request_id=REQUEST_ID
        )


def test_full_admission_rejects_stale_changed_or_latched_forward(monkeypatch, tmp_path):
    monkeypatch.setattr(policy, "__file__", str(tmp_path / "diagnostic_policy.py"))
    monkeypatch.setattr(policy, "verify_frozen", lambda p: None)
    request = policy.requests(PLAN, START)["create-small"]
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"plan_sha256": policy.sha(PLAN), "started_at": START.isoformat()})
    )
    admission = {
        "phase_started_at": START.isoformat(),
        "diagnostic_plan_sha256": policy.sha(PLAN),
        "request_sha256": policy.sha(request),
        "action": "create-small",
        "fresh_originals_and_old_namespace_guard_passed": True,
        "guard_completed_at": START.isoformat(),
        "guard_receipt": str(tmp_path / "guard-test.json"),
        "ledger": {},
    }
    (tmp_path / "guard-test.json").write_text(
        json.dumps(
            {
                "complete": True,
                "fresh_originals_and_old_namespace_guard_passed": True,
                "completed_at": START.isoformat(),
                "ledger": {},
                "prior": {"acceptable_observed_state": True, "residue": []},
            }
        )
    )
    policy.verify_admission(PLAN, request, admission, START + timedelta(seconds=1))
    with pytest.raises(ValueError):
        policy.verify_admission(PLAN, request, admission, START + timedelta(seconds=61))
    changed = copy.deepcopy(request)
    changed["data"]["networkInterfaces"][0]["accessConfigs"] = [
        {"type": "ONE_TO_ONE_NAT"}
    ]
    altered_admission = {**admission, "request_sha256": policy.sha(changed)}
    with pytest.raises(ValueError):
        policy.verify_admission(PLAN, changed, altered_admission, START)
    (tmp_path / "FORWARD-FAILURE.json").write_text("{}")
    with pytest.raises(ValueError):
        policy.verify_admission(PLAN, request, admission, START)


def test_no_owner_approval_no_frozen_execution(monkeypatch, tmp_path):
    monkeypatch.setattr(policy, "__file__", str(tmp_path / "diagnostic_policy.py"))
    with pytest.raises(FileNotFoundError):
        policy.verify_frozen(PLAN)
    (tmp_path / "approval.json").write_text(
        json.dumps({"approved": False, "plan_sha256": policy.sha(PLAN)})
    )
    with pytest.raises(ValueError):
        policy.verify_frozen(PLAN)
