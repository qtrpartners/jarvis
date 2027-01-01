"""Independent local read-only monitor for the sole approved diagnostic phase."""

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import diagnostic_guard
import diagnostic_policy as policy


def main():
    os.umask(0o077)
    root = Path(__file__).parent
    p = json.loads((root / "plan-private.json").read_text())
    policy.verify_frozen(p)
    phase = json.loads((root / "phase-intent.json").read_text())
    if phase["plan_sha256"] != policy.sha(p):
        raise ValueError("One exact approved phase required")
    started = policy.epoch(phase["started_at"])
    out = root / "monitor"
    out.mkdir(mode=0o700, exist_ok=False)
    streak = attempt = 0
    last_complete = None
    while True:
        now = datetime.now(timezone.utc)
        if (now - started).total_seconds() >= p["phase_seconds"] or now >= policy.epoch(
            p["cleanup_before"]
        ):
            (out / "RESULT.json").write_text(
                json.dumps(
                    {
                        "passed": False,
                        "reason": "deadline exhausted",
                        "streak": streak,
                        "full_cleanup_certainty_claimed": False,
                    }
                )
                + "\n"
            )
            return 1
        attempt += 1
        try:
            ledger_path = root / "ledger-private.json"
            ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
            value = diagnostic_guard.observe(p, ledger, observe_inflight=True)
            absent = all(
                v is None for v in value["new_namespace"].values()
            ) and not value.get("pending_owned_operations")
            (out / ("sample-" + str(attempt) + ".json")).write_text(
                json.dumps(value, indent=2) + "\n"
            )
            completed = time.monotonic()
            if absent and (root / "FORWARD-CLOSED.json").exists():
                if last_complete is None or completed - last_complete >= 60:
                    streak += 1
                    last_complete = completed
            else:
                streak = 0
                last_complete = None
            (out / "CURRENT.json").write_text(
                json.dumps(
                    {
                        "at": value["completed_at"],
                        "streak": streak,
                        "new_namespace_absent": absent,
                        "old_acceptance_unresolved": True,
                        "full_cleanup_certainty_claimed": False,
                    }
                )
                + "\n"
            )
            if streak >= 10:
                (out / "RESULT.json").write_text(
                    json.dumps(
                        {
                            "passed_observed_absence": True,
                            "streak": streak,
                            "at": value["completed_at"],
                            "old_acceptance_unresolved": True,
                            "full_cleanup_certainty_claimed": False,
                            "mutations": 0,
                        }
                    )
                    + "\n"
                )
                return 0
        except (OSError, ValueError, subprocess.SubprocessError, KeyError) as error:
            streak = 0
            last_complete = None
            (out / ("gap-" + str(attempt) + ".json")).write_text(
                json.dumps(
                    {
                        "at": datetime.now(timezone.utc).isoformat(),
                        "error": type(error).__name__,
                        "streak_reset": True,
                    }
                )
                + "\n"
            )
            (root / "FORWARD-FAILURE.json").write_text(
                json.dumps({"reason": "independent read gap/drift", "no_retry": True})
                + "\n"
            )
        time.sleep(15)


if __name__ == "__main__":
    raise SystemExit(main())
