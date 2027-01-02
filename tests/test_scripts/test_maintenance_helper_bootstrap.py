import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("dependency_available", [True, False])
@pytest.mark.parametrize("classic_store", [True, False])
@pytest.mark.parametrize("config_matches", [True, False])
def test_observed_docker_dependency_controls_helper_readiness(
    tmp_path, monkeypatch, dependency_available, classic_store, config_matches
):
    """Replay the actual nftables omission before any ready/auth publication."""
    calls, published, auth, installed = [], [], [], set()
    prefix = "jarvis-forward-11223344"
    image = "sha256:" + "a" * 64
    config = {
        "prefix": prefix,
        "docker_packages": [
            {"name": name} for name in ["containerd.io", "docker-ce", "docker-ce-cli"]
        ],
        "postgres_reference": "docker.io/library/postgres@sha256:"
        "73e58c1416f6a41db12def341b6ae0b2da6f279e7a8474c866ea7f81c5634986",
        "postgres_image_id": image,
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    def metadata(name):
        return {
            "instance/name": prefix + "-helper",
            "instance/id": "1234567",
            "instance/disks/?recursive=true": '[{"index": 0}]',
        }[name]

    def command(args, **kwargs):
        calls.append(args)
        if args[:2] == ["apt-get", "install"]:
            installed.update(v for v in args[2:] if not v.startswith("-"))
            if not dependency_available:
                installed.discard("nftables")
        if args[:2] == ["dpkg", "-i"] and "nftables" not in installed:
            raise subprocess.CalledProcessError(1, args)
        if args[:2] == ["dpkg", "-i"]:
            assert json.loads((tmp_path / "system/etc/docker/daemon.json").read_text()) == {
                "features": {"containerd-snapshotter": False},
                "storage-driver": "overlay2",
            }
        if args[:2] == ["docker", "save"]:
            Path(args[args.index("--output") + 1]).write_bytes(b"retained fixture archive")

    base = SimpleNamespace(
        metadata=metadata,
        install_code=lambda *args: None,
        command=command,
        download_package=lambda package, target: target.write_bytes(b"fixture"),
        publish=lambda *args: published.append(args),
    )
    monkeypatch.setitem(sys.modules, "qualified_bootstrap", base)
    source = Path(__file__).resolve().parents[2] / "scripts/maintenance_helper_bootstrap.py"
    spec = importlib.util.spec_from_file_location("helper_prerequisite_fixture", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module.subprocess,
        "check_output",
        lambda args, **kwargs: (
            json.dumps(
                {
                    "Driver": "overlay2" if classic_store else "overlayfs",
                    "DriverStatus": [["Backing Filesystem", "extfs"]]
                    if classic_store
                    else [["driver-type", "io.containerd.snapshotter.v1"]],
                }
            )
            if "info" in args
            else json.dumps([{"Id": image if config_matches else "sha256:" + "b" * 64}])
        ),
    )
    from scripts import maintenance_copy_boot

    monkeypatch.setattr(maintenance_copy_boot, "observe_auth", lambda *args: auth.append(args))
    if dependency_available and classic_store and config_matches:
        module.main(path, root_base=tmp_path / "helper", system_root=tmp_path / "system")
        assert len(published) == 1 and published[0][0] == "ready"
        assert published[0][1]["daemons_masked"] is True
        assert auth == [(prefix, "helper")]
        assert calls.index(next(v for v in calls if v[:2] == ["apt-get", "install"])) < calls.index(
            next(v for v in calls if v[:2] == ["dpkg", "-i"])
        )
    elif not dependency_available:
        with pytest.raises(subprocess.CalledProcessError):
            module.main(path, root_base=tmp_path / "helper", system_root=tmp_path / "system")
        assert not published and not auth
        assert not any(v[:2] == ["docker", "pull"] for v in calls)
    elif not classic_store:
        with pytest.raises(ValueError, match="classic overlay2"):
            module.main(path, root_base=tmp_path / "helper", system_root=tmp_path / "system")
        assert not published and not auth
        assert not any(v[:2] == ["docker", "pull"] for v in calls)
    else:
        with pytest.raises(ValueError, match="PostgreSQL config digest differs"):
            module.main(path, root_base=tmp_path / "helper", system_root=tmp_path / "system")
        assert not published and not auth
        assert any(v[:2] == ["docker", "pull"] for v in calls)
        assert not any(v[:2] == ["docker", "save"] for v in calls)
