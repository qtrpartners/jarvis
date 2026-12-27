"""Locked runtime profiles, baked identity and deterministic qualification workloads."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import Field, model_validator

from jobs.common.data_access.models import Model

ProfileName = Literal["core", "quant", "ml", "gpu"]
POLICY: dict[str, Any] = {
    "schema_version": 1,
    "revision": "profiles-v1",
    "owner": "platform-runtime",
    "support": "Exact release digests only; requalify on lock, driver or hardware change.",
    "profiles": {
        "core": {"extras": [], "required": ["numpy", "polars", "pyarrow"]},
        "quant": {"extras": ["quant"], "required": ["statsmodels", "scipy"]},
        "ml": {"extras": ["ml"], "required": ["scikit-learn", "statsmodels"]},
        "gpu": {
            "extras": ["gpu"],
            "required": ["cupy-cuda12x", "scikit-learn", "statsmodels"],
        },
    },
}


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class ProfileError(ValueError):
    pass


class ProfileIdentity(Model):
    schema_version: Literal[1] = 1
    profile: ProfileName
    cloud: Literal["gcp", "aws", "azure"]
    architecture: Literal["amd64", "arm64"]
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    lock_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    inventory: dict[str, str]
    inventory_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def valid(self) -> ProfileIdentity:
        if self.policy_hash != digest(POLICY) or self.inventory_hash != digest(self.inventory):
            raise ProfileError("runtime profile policy or inventory changed")
        if self.profile == "gpu" and (self.architecture != "amd64" or self.cloud != "gcp"):
            raise ProfileError("GPU v1 supports only GCP Linux amd64 with NVIDIA L4")
        required = POLICY["profiles"][self.profile]["required"]
        if not all(package in self.inventory for package in required):
            raise ProfileError("runtime is missing a profile dependency")
        if self.profile != "gpu" and any(name.startswith("cupy") for name in self.inventory):
            raise ProfileError("CPU profiles cannot carry an accelerator dependency")
        return self

    def allows(self, resource: str) -> None:
        if (resource == "gpu-l4") != (self.profile == "gpu"):
            raise ProfileError("GPU profile and accelerator allocation must agree")


def inventory() -> dict[str, str]:
    return {
        d.metadata["Name"].lower().replace("_", "-"): d.version
        for d in importlib.metadata.distributions()
        if d.metadata.get("Name")
    }


def architecture() -> Literal["amd64", "arm64"]:
    return cast(
        Literal["amd64", "arm64"],
        {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64"}[platform.machine()],
    )


def read(path: Path = Path("/app/runtime-profile.json")) -> ProfileIdentity:
    return ProfileIdentity.model_validate_json(path.read_bytes())


def verify(identity: ProfileIdentity, *, root: Path = Path("/app")) -> None:
    actual = read(root / "runtime-profile.json")
    if actual != identity or actual.architecture != architecture() or platform.system() != "Linux":
        raise ProfileError("request differs from the baked runtime profile")
    if hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest() != actual.lock_hash:
        raise ProfileError("runtime profile lock changed")
    if inventory() != actual.inventory:
        raise ProfileError("installed runtime differs from its frozen profile")


def workload(profile: ProfileName) -> dict[str, float]:
    """Small numerical contracts; a GPU result requires an actual CUDA device."""
    import numpy as np

    x = np.arange(1, 9, dtype=np.float64)
    result = {"sum_squares": float(x @ x)}
    if result["sum_squares"] != 204.0:
        raise ProfileError("core numerical contract failed")
    if profile in {"quant", "ml", "gpu"}:
        import statsmodels.api as sm

        fit = sm.OLS(3.0 + 2.0 * x, sm.add_constant(x)).fit()
        if not np.allclose(fit.params, [3.0, 2.0], atol=1e-10, rtol=0):
            raise ProfileError("quant numerical contract failed")
        result["slope"] = float(fit.params[1])
    if profile in {"ml", "gpu"}:
        from sklearn.linear_model import LinearRegression

        model = LinearRegression().fit(x.reshape(-1, 1), 3.0 + 2.0 * x)
        prediction = float(model.predict([[9.0]])[0])
        if abs(prediction - 21.0) > 1e-10:
            raise ProfileError("ML numerical contract failed")
        result["prediction"] = prediction
    if profile == "gpu":
        import cupy as cp

        if cp.cuda.runtime.getDeviceCount() != 1:
            raise ProfileError("GPU profile requires exactly one CUDA device")
        properties = cp.cuda.runtime.getDeviceProperties(0)
        if b"L4" not in properties["name"] or cp.cuda.runtime.driverGetVersion() < 12000:
            raise ProfileError("unqualified GPU hardware or driver")
        gpu = cp.asarray(x)
        value = float(cp.asnumpy(gpu @ gpu))
        cp.cuda.Stream.null.synchronize()
        if value != result["sum_squares"]:
            raise ProfileError("CUDA and CPU results differ")
        result |= {
            "gpu_sum_squares": value,
            "cuda_driver": float(cp.cuda.runtime.driverGetVersion()),
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["bake", "verify", "exercise"])
    parser.add_argument("--profile", choices=list(POLICY["profiles"]), default="core")
    parser.add_argument("--cloud", choices=["gcp", "aws", "azure"], default="gcp")
    parser.add_argument("--root", type=Path, default=Path("/app"))
    args = parser.parse_args()
    if args.action == "bake":
        packages = inventory()
        identity = ProfileIdentity(
            profile=args.profile,
            cloud=args.cloud,
            architecture=architecture(),
            policy_hash=digest(POLICY),
            lock_hash=hashlib.sha256((args.root / "uv.lock").read_bytes()).hexdigest(),
            inventory=packages,
            inventory_hash=digest(packages),
        )
        (args.root / "runtime-profile.json").write_text(identity.model_dump_json(indent=2) + "\n")
    else:
        identity = read(args.root / "runtime-profile.json")
        verify(identity, root=args.root)
        print(
            json.dumps(
                workload(identity.profile) if args.action == "exercise" else identity.model_dump()
            )
        )


if __name__ == "__main__":
    main()
