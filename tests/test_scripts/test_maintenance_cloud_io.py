import io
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
