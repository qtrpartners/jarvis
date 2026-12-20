import json
import os
import subprocess

import pytest

from scripts import gcp_promotion_deploy as deploy


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "RUNTIME", tmp_path)
    monkeypatch.setenv("JARVIS_PRODUCTION_SSH_USER", "sa_123")
    return tmp_path


def test_certificate_transport_preserves_ctl_and_rsync_commands(runtime):
    commands = [
        (
            ["sa_123@research-prod-control", "printf %s 'a b' > /tmp/example"],
            "printf %s 'a b' > /tmp/example",
        ),
        (
            [
                "-l",
                "sa_123",
                "research-prod-feed",
                "rsync",
                "--server",
                "-logDtprze.iLsfxCIvu",
                ".",
                "/opt/research/feed/",
            ],
            "rsync --server -logDtprze.iLsfxCIvu . /opt/research/feed/",
        ),
    ]
    for arguments, remote in commands:
        command = deploy.ssh_command(arguments)
        assert command[:3] == ["gcloud", "compute", "ssh"]
        assert "--tunnel-through-iap" in command
        assert "--strict-host-key-checking=yes" in command
        assert "--ssh-key-expire-after=1h" in command
        assert "--command=" + remote in command
        assert "--project=qtr-jarvis-prod" in command


@pytest.mark.parametrize(
    "arguments",
    [
        ["-o", "ProxyCommand=unreviewed", "research-prod-control", "true"],
        ["wrong@research-prod-control", "true"],
        ["-l", "wrong", "research-prod-control", "true"],
        ["research-stage-control", "true"],
        ["research-prod-control"],
    ],
)
def test_transport_rejects_unexpected_host_user_or_options(runtime, arguments):
    with pytest.raises(RuntimeError):
        deploy.ssh_command(arguments)


def test_wrapper_survives_cleanup_process_and_avoids_path_recursion(runtime, monkeypatch):
    monkeypatch.setattr(
        deploy,
        "output",
        lambda args: json.dumps(
            {"posixAccounts": [{"username": "sa_123"}]}
            if "describe-profile" in args
            else [
                {
                    "name": "research-prod-" + role,
                    "deletionProtection": True,
                    "networkInterfaces": [{"networkIP": "10.30.0.2"}],
                }
                for role in deploy.ROLES
            ]
        ),
    )
    monkeypatch.setattr(
        deploy.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a[0], 0, stdout="", stderr=""),
    )
    monkeypatch.setenv("PATH", os.environ["PATH"])
    previous_path = os.environ["PATH"]
    assert deploy.setup_ssh() == "sa_123"
    wrapper = (runtime / "bin/ssh").read_text()
    assert "JARVIS_PRODUCTION_SSH_USER=sa_123 exec" in wrapper
    assert str(runtime / "bin") not in wrapper
    assert previous_path in wrapper
    assert "scripts.gcp_promotion_deploy ssh" in wrapper


@pytest.mark.parametrize("stored", [False, True])
def test_cleanup_handles_certificate_only_login_and_deletes_only_its_key(
    runtime, monkeypatch, stored
):
    (runtime / "production-notebook-started.json").write_text(
        json.dumps({"project": deploy.PROJECT, "zone": deploy.ZONE})
    )
    (runtime / "production-ssh-key.pub").write_text("ssh-rsa own-key comment")
    keys = [{"key": "ssh-rsa unrelated-key comment"}]
    if stored:
        keys.append({"key": "ssh-rsa own-key different-comment"})
    monkeypatch.setattr(
        deploy,
        "output",
        lambda args: json.dumps({"sshPublicKeys": {str(i): key for i, key in enumerate(keys)}}),
    )
    calls = []
    monkeypatch.setattr(deploy.subprocess, "run", lambda args, **kw: calls.append(args))
    evidence = runtime / "evidence"
    deploy.cleanup(evidence)
    removals = [args for args in calls if "remove" in args]
    assert len(removals) == int(stored)
    if stored:
        assert f"--key-file={runtime / 'production-ssh-key.pub'}" in removals[0]
    assert json.loads((evidence / "cleanup.json").read_text())["status"] == "passed"
