"""Read-only export of the finished worker and independent supervisor traces."""

import hashlib
import json
import os
from pathlib import Path

import rehearsal_policy as policy

from scripts.maintenance_cloud_io import GCSState, GoogleJSON, canonical, digest

ROOT = Path(__file__).resolve().parent


def save(path, value):
    raw = canonical(value)
    with path.open("xb") as stream:
        stream.write(raw)
    return {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(raw).hexdigest()}


def main():
    os.umask(0o077)
    plan = json.loads((ROOT / "plan-private.json").read_text())
    policy.verify_assets(ROOT, plan)
    scope = json.loads((ROOT / "scope-private.json").read_text())
    launched = json.loads((ROOT / "runtime-launched.json").read_text())
    scope_sha256 = digest(scope)
    if launched["scope_sha256"] != scope_sha256 or not (ROOT / "worker-exited.json").is_file():
        raise ValueError("Exact scope and exited worker required before final export")
    exited = json.loads((ROOT / "worker-exited.json").read_text())
    pid = launched["pid"]
    if (
        not isinstance(pid, int)
        or isinstance(pid, bool)
        or pid <= 0
        or exited.get("pid") != pid
        or not isinstance(exited.get("returncode"), int)
    ):
        raise ValueError("Exact worker process exit receipt required")
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        pass
    else:
        raise ValueError("Worker is still present; trace export cannot be final")
    if scope["prefix"] != plan["prefix"]:
        raise ValueError("Current disposable scope required")
    state = GCSState(GoogleJSON(plan["gcloud"]), scope["state_bucket"], scope["prefix"])
    manifest = state.get("supervisor-trace-manifest.json")
    if (
        manifest.get("scope_sha256") != scope_sha256
        or manifest.get("complete") is not True
        or not 1 <= len(manifest.get("parts", [])) <= 128
    ):
        raise ValueError("Complete exact independent supervisor export required")
    out = ROOT / "runtime-traces"
    out.mkdir(mode=0o700)
    for actor in ["worker", "supervisor"]:
        (out / actor).mkdir(mode=0o700)
    index = {
        "scope_sha256": scope_sha256,
        "actors": {"worker": [], "supervisor": []},
        "record_counts": {"worker": 0, "supervisor": 0},
    }
    worker = Path(scope["operator_auth"]["evidence_directory"]) / "provider"
    records = []
    for path in sorted(worker.glob("*.json")):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 * 1024**2:
            raise ValueError("Real bounded worker trace required")
        records.append({"file": path.name, "value": json.loads(path.read_text())})
    if not records:
        raise ValueError("Worker trace is missing")
    # Bound each saved part independently; do not concatenate an unbounded export.
    part, used = [], 0
    for record in records:
        length = len(canonical(record))
        if used + length > 1024**2 and part:
            target = out / "worker" / ("part-" + str(len(index["actors"]["worker"])) + ".json")
            index["actors"]["worker"].append(
                save(target, {"scope_sha256": scope_sha256, "records": part})
            )
            part, used = [], 0
        part.append(record)
        used += length
    if part:
        target = out / "worker" / ("part-" + str(len(index["actors"]["worker"])) + ".json")
        index["actors"]["worker"].append(
            save(target, {"scope_sha256": scope_sha256, "records": part})
        )
    index["record_counts"]["worker"] = len(records)
    seen = set()
    for number, metadata in enumerate(manifest["parts"]):
        name = metadata["name"]
        if name != "supervisor-trace-part-" + str(number) + ".json" or name in seen:
            raise ValueError("Exact ordered supervisor part required")
        seen.add(name)
        value = state.get(name)
        if (
            value.get("scope_sha256") != scope_sha256
            or digest(value) != metadata["sha256"]
            or len(value["records"]) != metadata["records"]
        ):
            raise ValueError("Supervisor part scope/digest/count differs")
        index["record_counts"]["supervisor"] += len(value["records"])
        index["actors"]["supervisor"].append(save(out / "supervisor" / name, value))
    if index["record_counts"]["supervisor"] != manifest["records"]:
        raise ValueError("Complete supervisor manifest count required")
    save(ROOT / "runtime-traces.json", index)
    print(
        json.dumps(
            {
                "trace_exports_saved": True,
                "record_counts": index["record_counts"],
                "cloud_mutations": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
