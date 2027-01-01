import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("dependency_available", [True, False])
def test_observed_docker_dependency_controls_helper_readiness(
    tmp_path, monkeypatch, dependency_available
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
        module.subprocess, "check_output", lambda *args, **kwargs: json.dumps([{"Id": image}])
    )
    from scripts import maintenance_copy_boot

    monkeypatch.setattr(maintenance_copy_boot, "observe_auth", lambda *args: auth.append(args))
    if dependency_available:
        module.main(path, root_base=tmp_path / "helper")
        assert len(published) == 1 and published[0][0] == "ready"
        assert published[0][1]["daemons_masked"] is True
        assert auth == [(prefix, "helper")]
        assert calls.index(next(v for v in calls if v[:2] == ["apt-get", "install"])) < calls.index(
            next(v for v in calls if v[:2] == ["dpkg", "-i"])
        )
    else:
        with pytest.raises(subprocess.CalledProcessError):
            module.main(path, root_base=tmp_path / "helper")
        assert not published and not auth
        assert not any(v[:2] == ["docker", "pull"] for v in calls)
