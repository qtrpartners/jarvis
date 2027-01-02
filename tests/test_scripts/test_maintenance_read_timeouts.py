"""Safe read recovery for the observed TLS timeout; mutation/lease bounds stay."""

import io
import json
import ssl
from urllib.error import HTTPError, URLError

import pytest

from scripts.maintenance_cloud_io import GoogleJSON, ProviderError, transport_failure
from tests.test_scripts.test_maintenance_cloud_adapter import bundle as bundle


def client(outcomes, elapsed, tmp_path=None):
    if tmp_path is not None:
        tmp_path.chmod(0o700)
    api = GoogleJSON(evidence=tmp_path)
    clock, calls, tokens = [0.0], [], []
    api.clock = lambda: clock[0]

    def token():
        tokens.append(True)
        return "fixture-bearer"

    api.access_token = token

    class Opener:
        def open(self, request, timeout):
            index = len(calls)
            calls.append((request, timeout))
            clock[0] += elapsed[index]
            result = outcomes[index]
            if isinstance(result, BaseException):
                raise result
            return io.BytesIO(result)

    api.opener = Opener()
    return api, calls, tokens


def test_observed_handshake_timeout_recovers_one_get_with_remaining_budget(tmp_path):
    error = URLError(TimeoutError(60, "private fixture-bearer transport detail"))
    api, calls, tokens = client([error, b'{"ready":true}'], [18.852846, 0.5], tmp_path)
    assert api.request("storage.googleapis.com", "storage/v1/b/fixture") == {"ready": True}
    assert len(calls) == 2 and calls[0][0] is calls[1][0]
    assert [x[1] for x in calls] == pytest.approx([30, 11.147154])
    assert len(tokens) == 1
    request = json.loads((tmp_path / "request-2.json").read_text())
    assert request["attempt"] == 2 and request["read_retry_of"] == 1
    failure = json.loads((tmp_path / "response-1.json").read_text())["failure"]
    assert failure["cause_type"] == "TimeoutError" and failure["errno"] == 60
    assert all(
        "fixture-bearer" not in p.read_text() and "private" not in p.read_text()
        for p in tmp_path.iterdir()
    )


@pytest.mark.parametrize("method", ["POST", "PATCH", "PUT", "DELETE"])
def test_mutations_never_repeat_a_transport_timeout(method):
    api, calls, _ = client([URLError(TimeoutError(60, "timeout"))], [1])
    with pytest.raises(URLError):
        api.request("run.googleapis.com", "v2/projects/fixture", method=method, data={})
    assert len(calls) == 1


def test_body_bearing_get_is_not_eligible_for_read_recovery():
    api, calls, _ = client([URLError(TimeoutError(60, "timeout"))], [1])
    with pytest.raises(URLError):
        api.request("storage.googleapis.com", "storage/v1/b/fixture", data={})
    assert len(calls) == 1


@pytest.mark.parametrize("elapsed", [30, 31])
def test_no_second_attempt_when_first_timeout_consumes_budget(elapsed):
    api, calls, _ = client([URLError(TimeoutError(60, "timeout"))], [elapsed])
    with pytest.raises(URLError):
        api.request("storage.googleapis.com", "storage/v1/b/fixture")
    assert len(calls) == 1


def test_a_second_timeout_is_terminal():
    error = URLError(TimeoutError(60, "timeout"))
    api, calls, _ = client([error, error], [18, 1])
    with pytest.raises(URLError):
        api.request("storage.googleapis.com", "storage/v1/b/fixture")
    assert len(calls) == 2


@pytest.mark.parametrize(
    "outcome", [b'{"ready":true}', HTTPError("https://fixture", 404, "missing", {}, io.BytesIO())]
)
def test_late_success_or_optional_absence_does_not_extend_budget(outcome):
    api, calls, _ = client([URLError(TimeoutError(60, "timeout")), outcome], [18, 13])
    with pytest.raises(TimeoutError, match="budget"):
        api.request("storage.googleapis.com", "storage/v1/b/fixture", optional=True)
    assert len(calls) == 2


@pytest.mark.parametrize(
    "error",
    [
        URLError(ssl.SSLCertVerificationError("bad certificate")),
        URLError(OSError(61, "refused")),
        RuntimeError("redirect refused"),
    ],
)
def test_certificate_other_network_and_redirect_errors_are_not_retried(error):
    api, calls, _ = client([error], [1])
    with pytest.raises(type(error)):
        api.request("storage.googleapis.com", "storage/v1/b/fixture")
    assert len(calls) == 1


def test_http_failure_is_never_read_retried():
    api, calls, _ = client(
        [HTTPError("https://fixture", 503, "unavailable", {}, io.BytesIO())], [1]
    )
    with pytest.raises(ProviderError):
        api.request("storage.googleapis.com", "storage/v1/b/fixture")
    assert len(calls) == 1


def test_tls_phase_diagnostic_omits_arbitrary_error_text():
    def do_handshake():
        raise TimeoutError(60, "private fixture-bearer")

    try:
        do_handshake()
    except TimeoutError as error:
        detail = transport_failure(URLError(error))
    assert detail == {
        "exception_type": "URLError",
        "cause_type": "TimeoutError",
        "errno": 60,
        "phase": "TLS_handshake",
    }


def test_recovered_read_cannot_extend_heartbeat_authorization(bundle):
    adapter, _, _, clock, _ = bundle
    api = GoogleJSON()
    api.clock = clock.time
    api.access_token = lambda: "fixture-bearer"
    calls = []

    class Opener:
        def open(self, request, timeout):
            calls.append(timeout)
            if len(calls) == 1:
                clock.value += 6
                raise URLError(TimeoutError(60, "handshake timeout"))
            return io.BytesIO(
                json.dumps(
                    {
                        "scope_sha256": adapter.scope_sha,
                        "supervisor_id": adapter.scope["supervisor_id"],
                        "at": clock.time(),
                    }
                ).encode()
            )

    class State:
        def get(self, name):
            return api.request("storage.googleapis.com", "storage/v1/b/fixture")

    api.opener = Opener()
    adapter.state = State()
    with pytest.raises(RuntimeError, match="heartbeat"):
        adapter.require_live_supervisor()
    assert calls == [30, 24]
