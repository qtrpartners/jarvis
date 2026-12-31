import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import guest_inspector as g


def put(root, name, value):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value)
    return p


def test_summary_never_exports_environment_or_command_secrets(tmp_path):
    put(
        tmp_path,
        "etc/systemd/system/jarvis-compose@.service",
        "[Service]\nExecStart=/bin/sh -c 'TOP_SECRET_COMMAND'\nEnvironment=TOKEN=TOP_SECRET_ENV\nRestart=on-failure\n",
    )
    put(tmp_path, "etc/docker/daemon.json", '{"auth": "TOP_SECRET_DAEMON"}')
    put(
        tmp_path,
        "var/lib/docker/containers/" + "a" * 64 + "/hostconfig.json",
        '{"RestartPolicy":{"Name":"always","MaximumRetryCount":0},"LogConfig":{"token":"TOP_SECRET_LOG"}}',
    )
    put(tmp_path, "opt/research/control/runtime.env", "DO_NOT_READ_PRIVATE_ENV")
    output = json.dumps(g.inspect_root(tmp_path, "control"))
    assert "TOP_SECRET" not in output and "DO_NOT_READ" not in output
    assert '"policy": "always"' in output and '"Restart": "on-failure"' in output


def test_mask_is_reported_without_following_dev_null(tmp_path):
    p = tmp_path / "etc/systemd/system/docker.service"
    p.parent.mkdir(parents=True)
    p.symlink_to("/dev/null")
    result = g.inspect_root(tmp_path, "control")
    assert result["units"][0]["masked"] is True


def test_absolute_link_is_rooted_in_clone_and_disallowed_target_is_not_read(tmp_path):
    secret = put(tmp_path, "etc/shadow", "DO_NOT_READ")
    p = tmp_path / "etc/systemd/system/jarvis-compose@.service"
    p.parent.mkdir(parents=True)
    p.symlink_to("/etc/shadow")
    assert g.confined(tmp_path, "etc/systemd/system/jarvis-compose@.service") == secret
    with pytest.raises(ValueError, match="allowlist"):
        g.inspect_root(tmp_path, "control")


def test_relative_root_escape_and_link_loop_are_rejected(tmp_path):
    (tmp_path / "escape").symlink_to("../../outside")
    with pytest.raises(ValueError):
        g.confined(tmp_path, "escape")
    (tmp_path / "loop").symlink_to("loop")
    with pytest.raises(ValueError):
        g.confined(tmp_path, "loop")


def test_nonsecret_release_metadata_is_parsed_but_private_env_is_untouched(
    tmp_path, monkeypatch
):
    value = "sha256:" + "f" * 64
    put(
        tmp_path,
        "opt/research/control/.env.tag",
        "IMAGE_TAG=release1\nIMAGE_DIGEST="
        + value
        + "\nIMAGE_DIGEST_SUFFIX=@"
        + value
        + "\n",
    )
    private = put(tmp_path, "opt/research/control/runtime.env", "PRIVATE")
    original = Path.read_bytes

    def checked(p):
        if p == private:
            pytest.fail("private runtime environment was read")
        return original(p)

    monkeypatch.setattr(Path, "read_bytes", checked)
    result = g.inspect_root(tmp_path, "control")
    assert result["release_metadata"]["tag"]["image_digest"] == value
    assert result["deployment_authorized"] is False


def test_unexpected_release_environment_field_blocks_collection(tmp_path):
    put(tmp_path, "opt/research/control/.env.tag", "PASSWORD=SECRET\n")
    with pytest.raises(ValueError, match="Unexpected field"):
        g.inspect_root(tmp_path, "control")


def test_custom_docker_root_is_reported_without_following_it(tmp_path):
    put(tmp_path, "etc/docker/daemon.json", '{"data-root":"/private/DO_NOT_EXPORT"}')
    output = json.dumps(g.inspect_root(tmp_path, "control"))
    assert '"custom_data_root": true' in output and "DO_NOT_EXPORT" not in output


def test_oversized_configuration_is_rejected(tmp_path, monkeypatch):
    put(tmp_path, "etc/systemd/system/docker.service", "12345")
    monkeypatch.setattr(g, "MAX_FILE", 4)
    with pytest.raises(ValueError, match="size"):
        g.inspect_root(tmp_path, "control")


def test_unreviewed_device_cannot_invoke_a_command(monkeypatch):
    monkeypatch.setattr(
        g.subprocess, "run", lambda *a, **kw: pytest.fail("command invoked")
    )
    with pytest.raises(ValueError):
        g.mounted_inspection("/dev/sda", "control")


def test_running_helper_container_daemon_prevents_mount(monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(g.subprocess, "run", run)
    with pytest.raises(ValueError, match="daemon"):
        g.mounted_inspection("/dev/disk/by-id/google-cold-control", "control")
    assert len(calls) == 1 and calls[0][0] == "systemctl"


def test_containerd_and_bind_metadata_do_not_export_private_paths(tmp_path):
    put(
        tmp_path,
        "etc/containerd/config.toml",
        'root="/private/DO_NOT_EXPORT"\nstate="/private/ALSO_PRIVATE"\n',
    )
    put(
        tmp_path,
        "var/lib/docker/containers/" + "a" * 64 + "/hostconfig.json",
        '{"RestartPolicy":{"Name":"always"},"Binds":["/private/SECRET_DATA:/home/analyst"],"Mounts":[{"Type":"volume","Source":"SECRET_VOLUME"}]}',
    )
    output = json.dumps(g.inspect_root(tmp_path, "control"))
    assert '"custom_root": true' in output
    assert "DO_NOT_EXPORT" not in output and "ALSO_PRIVATE" not in output
    assert "SECRET_DATA" not in output and "SECRET_VOLUME" not in output
    assert '"mount_types": ["volume"]' in output
