"""Launch the exact candidate Hub modules; export only code hashes and PID."""

import hashlib
import importlib
import json
import os
from pathlib import Path


def main():
    os.umask(0o077)
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / "candidate-manifest.json").read_text())
    expected_paths = {
        "jobs.common.workspaces.models": "overlay/workspaces/models.py",
        "jobs.common.workspaces.store": "overlay/workspaces/store.py",
        "jobs.common.dashboard.store": "overlay/dashboard/store.py",
        "jobs.common.dashboard.hub": "overlay/dashboard/hub.py",
        "jobs.common.workspaces.hub": "overlay/workspaces/hub.py",
    }
    if set(manifest["controller_modules"]) != set(expected_paths):
        raise RuntimeError("CandidateModuleSetMismatch")
    for name, relative in expected_paths.items():
        if manifest["controller_modules"][name]["path"] != relative:
            raise RuntimeError("CandidateModulePathMismatch")
    modules = {}
    for name, folder in [
        ("jobs.common.dashboard", "dashboard"),
        ("jobs.common.workspaces", "workspaces"),
    ]:
        package = importlib.import_module(name)
        package.__path__.insert(0, str(root / "overlay" / folder))
    for name, expected in manifest["controller_modules"].items():
        module = importlib.import_module(name)
        source = Path(module.__file__)
        if (
            source.is_symlink()
            or source.resolve() != (root / expected["path"]).resolve()
        ):
            raise RuntimeError("CandidateModulePathMismatch")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != expected["sha256"]:
            raise RuntimeError("CandidateModuleHashMismatch")
        modules[name] = digest
    proof = {
        "candidate_revision": manifest["candidate_revision"],
        "modules": modules,
        "pid": os.getpid(),
    }
    temporary = root / ("loaded-proof-" + str(os.getpid()) + ".json")
    temporary.write_text(json.dumps(proof) + "\n")
    temporary.replace(root / "loaded-controller-proof.json")
    from exception_observer import install_required

    install_required(manifest, root / "controlled-exceptions.json")
    importlib.import_module("jobs.common.workspaces.hub").main()


if __name__ == "__main__":
    main()
