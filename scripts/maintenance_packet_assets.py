"""Verify frozen rehearsal inputs, with an explicit final key-removal state."""

import hashlib
from pathlib import Path


def verify(root, plan, *, final_cleanup=False):
    root = Path(root)
    assets = plan.get("asset_sha256")
    if not assets:
        raise ValueError("Final complete asset freeze required")
    for name, wanted in assets.items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Confined asset required")
        path = root / relative
        if name == "key/client.pub" and final_cleanup:
            key = root / "key/client"
            if path.exists() or path.is_symlink() or key.exists() or key.is_symlink():
                raise ValueError("Temporary private and public key files must be absent")
            if (
                plan.get("public_key_sha256") != wanted
                or hashlib.sha256(plan["public_key"].encode()).hexdigest() != wanted
            ):
                raise ValueError("Reviewed public-key identity differs")
        elif (
            path.is_symlink()
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != wanted
        ):
            raise ValueError("Frozen reviewed asset differs")
    source = Path(plan["tooling_directory"])
    for name, wanted in {**plan["source_members"], **plan["tooling_sha256"]}.items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Confined tooling source required")
        path = source / relative
        if (
            path.is_symlink()
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != wanted
        ):
            raise ValueError("Frozen runtime or corrected tooling differs")
