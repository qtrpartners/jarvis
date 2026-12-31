import base64
import io
import json
from types import SimpleNamespace

import pytest

import auth_observer as observer

BLOB = base64.b64encode(b"synthetic-public-key-fixture").decode()


@pytest.fixture(autouse=True)
def no_host_auth_log_reads(monkeypatch):
    monkeypatch.setattr(
        observer,
        "open",
        lambda *args, **kwargs: io.BytesIO(b"Failed publickey for fixture\n"),
        raising=False,
    )


def test_stock_hook_arguments_are_constrained_and_no_shell_is_used():
    assert observer.authorized_argv(
        {"authorizedkeyscommand": "/usr/bin/google_authorized_keys"},
        "fixture",
        "ssh-ed25519",
        BLOB,
    ) == ["/usr/bin/google_authorized_keys", "fixture"]
    assert observer.authorized_argv(
        {"authorizedkeyscommand": "/usr/bin/google_authorized_keys %u"},
        "fixture",
        "ssh-ed25519",
        BLOB,
    ) == ["/usr/bin/google_authorized_keys", "fixture"]
    for command in [
        "none",
        "/bin/sh -c injected",
        "/usr/bin/google_authorized_keys --unknown",
    ]:
        with pytest.raises(ValueError):
            observer.authorized_argv(
                {"authorizedkeyscommand": command}, "fixture", "ssh-ed25519", BLOB
            )


@pytest.mark.parametrize("visible", [False, True])
def test_server_key_visibility_is_measured_without_exporting_keys(visible):
    calls = []

    def run(args):
        calls.append(args)
        if args[0] == "journalctl":
            return SimpleNamespace(
                returncode=0, stdout="Failed publickey for fixture\n", stderr=""
            )
        return SimpleNamespace(
            returncode=0,
            stdout=("ssh-ed25519 " + BLOB + " PRIVATE-COMMENT") if visible else "",
            stderr="",
        )

    value = observer.observe(
        {"authorizedkeyscommand": "/usr/bin/google_authorized_keys"},
        "fixture",
        "ssh-ed25519",
        BLOB,
        run,
    )
    assert value["expected_task_key_visible"] is visible
    assert BLOB not in json.dumps(value) and "PRIVATE-COMMENT" not in json.dumps(value)
    assert "fixture" not in "\n".join(value["auth_journal"])
    assert len(calls) == 2


def test_unsafe_auth_log_material_is_not_published():
    lines = observer.safe_auth_lines(
        "Bearer SECRET\nPRIVATE KEY data\npassword=secret\nFailed publickey for fixture\n",
        "fixture",
    )
    assert lines == ["Failed publickey for <task-user>"]


def test_configuration_capture_does_not_alter_authentication_policy():
    raw = "usepam yes\npubkeyauthentication yes\nauthorizedkeyscommand /usr/bin/google_authorized_keys\npasswordauthentication no\nloglevel DEBUG3\n"
    result = observer.config(raw)
    assert (
        result["usepam"] == "yes"
        and result["passwordauthentication"] == "no"
        and result["loglevel"] == "DEBUG3"
    )


def test_metadata_publication_is_bounded_and_leaves_query_headroom():
    assert observer.PUBLISH_INTERVAL >= 20
    with pytest.raises(ValueError, match="bounded"):
        observer.publish({"oversize": "x" * 14001})
