import io
import json
from urllib.error import HTTPError

import pytest

from scripts.maintenance_cloud_io import FileState, GCSState, GoogleJSON, NoRedirect, ProviderError


def test_local_shared_state_publishes_once_and_refuses_links(tmp_path):
    tmp_path.chmod(0o700)
    state = FileState(tmp_path)
    state.create("intent.json", {"mutation": "one"})
    assert state.get("intent.json") == {"mutation": "one"}
    with pytest.raises(FileExistsError):
        state.create("intent.json", {"mutation": "two"})
    (tmp_path / "link.json").symlink_to(tmp_path / "intent.json")
    with pytest.raises(OSError):
        state.get("link.json")
    with pytest.raises(ValueError):
        state.create("../escape.json", {})
    assert not list(tmp_path.glob(".pending-*"))


def test_gcs_writes_are_create_only_and_foreign_prefix_rejected():
    calls = []

    class API:
        def request(self, *args, **kwargs):
            calls.append((args, kwargs))
            return {}

    state = GCSState(API(), "jarvis-forward-fixture-state", "jarvis-forward-fixture")
    state.create("intent.json", {"action": "start"})
    assert calls[0][1]["query"]["ifGenerationMatch"] == "0"
    assert calls[0][1]["query"]["name"] == "jarvis-forward-fixture/intent.json"
    with pytest.raises(ValueError):
        state.create("../other.json", {})
    with pytest.raises(ValueError):
        GCSState(API(), "prod-bucket", "../prefix")


def test_mutating_http_error_is_never_retried_and_error_body_is_not_exposed():
    api = GoogleJSON()
    api.access_token = lambda: "fixture-only"
    calls = []

    class Opener:
        def open(self, request, timeout):
            calls.append(request)
            raise HTTPError(
                request.full_url, 503, "unavailable", {}, io.BytesIO(b"private-env-value")
            )

    api.opener = Opener()
    with pytest.raises(ProviderError) as failed:
        api.request("compute.googleapis.com", "compute/v1/projects/fixture", method="POST", data={})
    assert len(calls) == 1 and "private-env-value" not in str(failed.value)
    with pytest.raises(ValueError):
        api.request("attacker.example", "v1/steal")
    assert len(calls) == 1


def test_auth_redirect_cannot_forward_bearer_to_another_host():
    with pytest.raises(RuntimeError, match="redirect"):
        NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://attacker.example/")


def test_optional_404_only_applies_to_reads():
    api = GoogleJSON()
    api.access_token = lambda: "fixture-only"

    class Opener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 404, "missing", {}, None)

    api.opener = Opener()
    assert api.request("storage.googleapis.com", "storage/v1/b/fixture", optional=True) is None
    with pytest.raises(ProviderError):
        api.request(
            "storage.googleapis.com", "storage/v1/b/fixture", method="POST", data={}, optional=True
        )


def test_active_trace_is_private_retains_failure_and_redacts_bearer(tmp_path):
    tmp_path.chmod(0o700)
    api = GoogleJSON(evidence=tmp_path)
    api.access_token = lambda: "fixture-bearer"

    class Opener:
        def open(self, request, timeout):
            raise HTTPError(
                request.full_url,
                503,
                "unavailable",
                {},
                io.BytesIO(b'{"error":"schema bad fixture-bearer"}'),
            )

    api.opener = Opener()
    with pytest.raises(ProviderError):
        api.request("run.googleapis.com", "v2/projects/fixture", method="POST", data={})
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 2
    assert all("fixture-bearer" not in p.read_text() for p in files)
    response = json.loads((tmp_path / "response-1.json").read_text())
    assert response["status"] == 503 and "schema bad" in response["body"]
    assert "<redacted-bearer>" in response["body"]
    assert all(p.stat().st_mode & 0o077 == 0 for p in files)
