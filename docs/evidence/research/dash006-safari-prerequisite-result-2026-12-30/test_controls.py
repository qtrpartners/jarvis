import json
import ssl

import httpx
import pytest

import diagnose


@pytest.mark.parametrize(
    "receipt", [None, {"owner_confirmed_remote_automation_enabled": False}]
)
def test_no_automation_without_owner_enabled_confirmation(
    tmp_path, monkeypatch, receipt
):
    monkeypatch.setattr(diagnose, "ROOT", tmp_path)
    if receipt is not None:
        (tmp_path / "owner-enabled.json").write_text(json.dumps(receipt))
    with pytest.raises((FileNotFoundError, RuntimeError)):
        diagnose.main()
    assert not (tmp_path / "one-local-attempt.json").exists()


@pytest.mark.parametrize(
    "proxy", [None, {"proxyType": "manual", "httpProxy": "127.0.0.1:1234"}]
)
def test_bypass_key_is_absent_even_when_testing_routing(proxy):
    request = diagnose.capabilities(proxy)["capabilities"]["alwaysMatch"]
    assert "acceptInsecureCerts" not in request
    assert request.get("proxy") == proxy


@pytest.mark.parametrize("value", [None, True, 0, "false"])
def test_missing_or_malformed_strict_capability_never_passes(value):
    with pytest.raises(
        RuntimeError, match="ExplicitStrictCertificateCapabilityRequired"
    ):
        diagnose.require_strict({"browserName": "Safari", "acceptInsecureCerts": value})


def test_unknown_local_certificate_rejects_before_application_request(tmp_path):
    with diagnose.serve(tmp_path, tls=True) as (port, visits):
        with httpx.Client(trust_env=False) as api, pytest.raises(httpx.ConnectError):
            api.get(f"https://127.0.0.1:{port}/")
        assert visits == []
        # Trust only this fixture certificate in this one test client: proves the
        # endpoint itself works without changing any operating-system trust.
        context = ssl.create_default_context(
            cafile=str(tmp_path / "untrusted-cert.pem")
        )
        with httpx.Client(verify=context, trust_env=False) as api:
            assert diagnose.SENTINEL in api.get(f"https://127.0.0.1:{port}/").text
        assert visits == ["/"]
