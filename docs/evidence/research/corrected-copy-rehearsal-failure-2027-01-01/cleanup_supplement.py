"""Read-only supplemental cleanup; never qualify the failed frozen wrapper."""

import hashlib
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError

import cleanup_observer
import rehearsal_policy as policy

ROOT = Path(__file__).resolve().parent


def main():
    os.umask(0o077)
    p = json.loads((ROOT / "plan-private.json").read_text())
    phase = json.loads((ROOT / "phase-intent.json").read_text())
    if phase["plan_sha256"] != policy.sha(p) or not (ROOT / "FORWARD-CLOSED.json").is_file():
        raise ValueError("Exact closed phase required")
    if hashlib.sha256(p["public_key"].encode()).hexdigest() != p["asset_sha256"]["key/client.pub"]:
        raise ValueError("Retained public-key content is not the reviewed content")
    for name, wanted in p["asset_sha256"].items():
        path = ROOT / name
        if name == "key/client.pub":
            if path.exists() or (ROOT / "key/client").exists():
                raise ValueError("Both temporary key files must be absent")
        elif path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != wanted:
            raise ValueError("Frozen asset changed")
    for name, wanted in {**p["source_members"], **p["tooling_sha256"]}.items():
        if hashlib.sha256((Path(p["tooling_directory"]) / name).read_bytes()).hexdigest() != wanted:
            raise ValueError("Frozen runtime/tooling changed")
    out = ROOT / "supplemental-cleanup-observer"
    out.mkdir(mode=0o700)
    deadline = policy.epoch(phase["cleanup_before"])
    streak, attempt, last = 0, 0, None
    while streak < 10:
        if datetime.now(UTC) >= deadline:
            raise TimeoutError("Original cleanup deadline exhausted")
        if last is not None:
            while time.monotonic() - last < 60:
                time.sleep(min(1, max(0, 60 - (time.monotonic() - last))))
        attempt += 1
        try:
            value = cleanup_observer.observe(p)
        except (HTTPError, URLError, TimeoutError, subprocess.TimeoutExpired, OSError) as error:
            (out / f"gap-{attempt}.json").write_text(json.dumps({
                "at": datetime.now(UTC).isoformat(), "error_type": type(error).__name__,
                "streak_reset": True,
            }) + "\n")
            streak, last = 0, time.monotonic()
            continue
        (out / f"sample-{attempt}.json").write_text(json.dumps(value, indent=2) + "\n")
        if not value["acceptable_observed_state"] or not value["new_phase_operations_reconciled"]:
            raise ValueError("Task residue or unresolved exact operation remains")
        if datetime.now(UTC) >= deadline:
            raise TimeoutError("Observation completed after the original deadline")
        streak += 1
        last = time.monotonic()
        current = {"at": value["completed_at"], "complete_samples": streak,
                   "exact_Compute_operations": value["operations"]["exact_known_count"],
                   "new_scope_residue_absent": True, "prior_acceptance_unresolved": True,
                   "frozen_wrapper_qualified": False, "rehearsal_qualified": False}
        (out / "CURRENT.json").write_text(json.dumps(current, indent=2) + "\n")
        print(json.dumps(current), flush=True)
    result = {**current, "spacing_seconds_at_least": 60, "mutations": 0,
              "supplemental_scope_cleanup_verified": True,
              "full_estate_cleanup_certainty_claimed": False,
              "qualification_result": "FAILED helper bootstrap; frozen wrapper not qualified"}
    (out / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
