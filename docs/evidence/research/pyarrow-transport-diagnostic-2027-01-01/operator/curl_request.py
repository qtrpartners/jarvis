"""One explicitly admitted existing-curl transaction; no operation sequencing."""

import hashlib
import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import diagnostic_policy as policy


def send(p, request, admission, evidence, *, request_id=None):
    recorded = json.loads(Path(admission).read_text())
    policy.verify_admission(p, request, recorded, datetime.now(timezone.utc))
    if request["host"] not in {
        "compute.googleapis.com",
        "iam.googleapis.com",
    } or request["method"] not in {"POST", "DELETE"}:
        raise ValueError("Diagnostic endpoint outside scope")
    path = request["path"]
    if (
        not path.startswith(
            ("compute/v1/projects/qtr-jarvis-prod/", "v1/projects/qtr-jarvis-prod/")
        )
        or ".." in path.split("/")
        or "?" in path
        or "#" in path
    ):
        raise ValueError("Canonical scoped path required")
    query = dict(request.get("query", {}))
    if request["host"] == "compute.googleapis.com":
        if (
            not request_id
            or str(uuid.UUID(request_id)) != request_id
            or uuid.UUID(request_id).int == 0
        ):
            raise ValueError("Unique recorded requestId required")
        query["requestId"] = request_id
    url = "https://" + request["host"] + "/" + path
    if query:
        url += "?" + urlencode(query)
    raw = (
        json.dumps(request["data"], sort_keys=True, separators=(",", ":")).encode()
        if "data" in request
        else b""
    )
    if len(raw) > 2 * 1024**2:
        raise ValueError("Bounded body required")
    evidence = Path(evidence)
    expected_name = recorded["action"]
    if request["method"] == "DELETE":
        expected_name = (
            "delete-"
            + recorded["cleanup_kind"]
            + "-"
            + recorded["resource_observation"]["name"].rsplit("/", 1)[-1]
        )
    if (
        evidence.resolve()
        != (Path(__file__).parent / "transactions" / expected_name).resolve()
    ):
        raise ValueError("One exclusive evidence path per admitted action required")
    evidence.parent.mkdir(mode=0o700, exist_ok=True)
    evidence.mkdir(mode=0o700, exist_ok=False)
    body = evidence / "body-private.json"
    if raw:
        body.write_bytes(raw)
        body.chmod(0o600)
    token = subprocess.check_output(
        [p["gcloud"], "auth", "print-access-token"], text=True, timeout=30
    ).strip()
    timeout = 120 if path.endswith("/instances") and request["method"] == "POST" else 45
    options = [
        ("url", url),
        ("request", request["method"]),
        ("header", "Authorization: Bearer " + token),
        ("header", "Content-Type: application/json"),
        ("connect-timeout", "10"),
        ("max-time", str(timeout)),
        ("max-filesize", str(2 * 1024**2)),
        (
            "write-out",
            "\n__JARVIS_METRICS__%{http_code} %{size_upload} %{time_connect} %{time_starttransfer} %{time_total}",
        ),
    ]
    if raw:
        options.append(("data-binary", "@" + str(body)))
    config = "\n".join(k + " = " + json.dumps(v) for k, v in options) + "\n"
    (evidence / "intent.json").write_text(
        json.dumps(
            {
                "at": time.time(),
                "request_sha256": policy.sha(request),
                "request_id": request_id,
                "wire_body_bytes": len(raw),
                "retry": False,
            },
            indent=2,
        )
        + "\n"
    )
    try:
        result = subprocess.run(
            [
                "/usr/bin/curl",
                "--disable",
                "--silent",
                "--show-error",
                "--http1.1",
                "--retry",
                "0",
                "--proto",
                "=https",
                "--config",
                "-",
            ],
            input=config.encode(),
            capture_output=True,
            timeout=timeout + 5,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        (evidence / "result.json").write_text(
            json.dumps(
                {
                    "at": time.time(),
                    "acceptance": "unresolved",
                    "failure": "controller process deadline",
                    "automatic_retry": False,
                }
            )
            + "\n"
        )
        if request["method"] != "DELETE":
            (Path(__file__).parent / "FORWARD-FAILURE.json").write_text(
                json.dumps(
                    {
                        "action": recorded["action"],
                        "acceptance": "unresolved",
                        "no_retry": True,
                    }
                )
                + "\n"
            )
        raise RuntimeError(
            "Acceptance unresolved; reconcile only, no replay"
        ) from error
    payload, separator, metrics = result.stdout.rpartition(b"\n__JARVIS_METRICS__")
    if not separator:
        payload, metrics = result.stdout, b""
    clean = payload.replace(token.encode(), b"<redacted-bearer>")
    (evidence / "response-private.bin").write_bytes(clean)
    (evidence / "result.json").write_text(
        json.dumps(
            {
                "at": time.time(),
                "returncode": result.returncode,
                "metrics": metrics.decode(errors="replace"),
                "stderr": result.stderr.decode(errors="replace").replace(
                    token, "<redacted-bearer>"
                ),
                "response_sha256": hashlib.sha256(payload).hexdigest(),
                "automatic_retry": False,
            },
            indent=2,
        )
        + "\n"
    )
    status = int(metrics.split()[0]) if metrics else 0
    if result.returncode or not 200 <= status < 300:
        if request["method"] != "DELETE":
            (Path(__file__).parent / "FORWARD-FAILURE.json").write_text(
                json.dumps(
                    {
                        "action": recorded["action"],
                        "HTTP_status": status,
                        "curl_status": result.returncode,
                        "no_retry": True,
                    }
                )
                + "\n"
            )
        raise RuntimeError(
            "Request failed/acceptance uncertain; read-reconcile only, no replay"
        )
    if token.encode() in payload:
        if request["method"] != "DELETE":
            (Path(__file__).parent / "FORWARD-FAILURE.json").write_text(
                json.dumps(
                    {
                        "action": recorded["action"],
                        "failure": "unexpected credential in response",
                        "no_retry": True,
                    }
                )
                + "\n"
            )
        raise RuntimeError("Unexpected credential in response; redacted evidence only")
    try:
        return json.loads(payload) if payload else {}
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        if request["method"] != "DELETE":
            (Path(__file__).parent / "FORWARD-FAILURE.json").write_text(
                json.dumps(
                    {
                        "action": recorded["action"],
                        "failure": "unparseable response",
                        "no_retry": True,
                    }
                )
                + "\n"
            )
        raise RuntimeError("Unparseable reply; reconcile only, no replay") from error
