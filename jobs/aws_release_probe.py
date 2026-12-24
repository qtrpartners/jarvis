"""Admission-accounted AWS release probe; synthetic scratch output only."""

from __future__ import annotations

import argparse
import json
import os
import re
import time

from ctl.release_probe import RESULT_PREFIX, run_probe
from jobs.common.metrics import emit
from jobs.common.resources import Admission, AdmissionConfig, cost_labels


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9a-f]{32}", args.release_id):
        raise ValueError("AWS release probe requires one owned UUID identifier")
    if os.environ.get("RP_RESOURCE_CLASS") != "small":
        raise ValueError("AWS release qualification uses the canonical small class")
    admission = Admission(AdmissionConfig.from_env())
    attempt = None
    state = "failed"
    started = time.monotonic()
    labels = {"job": "staging_probe", "state": "started", "resource_class": "small"}
    try:
        attempt = admission.acquire("small", cost_labels("small"))
        print("RESOURCE_ATTEMPT " + json.dumps({"id": attempt}), flush=True)
        emit("job_attempts", 1, **labels)
        emit("resource_attempts", 1, **{**labels, "state": "admitted"})
        result = run_probe(args.release_id, "aws")
        print(RESULT_PREFIX + json.dumps(result, sort_keys=True), flush=True)
        state = "complete"
        emit("publication_events", 1, job="staging_probe", state="published")
        return 0
    except Exception:
        # Provider/connection details and credential values are never printed.
        return 1
    finally:
        if attempt is not None:
            admission.finish(attempt, state)
            outcome = "succeeded" if state == "complete" else "failed"
            emit("resource_attempts", 1, **{**labels, "state": state})
            emit("job_attempts", 1, **{**labels, "state": outcome})
            emit("job_duration_seconds", time.monotonic() - started, **{**labels, "state": outcome})
        admission.close()


if __name__ == "__main__":
    raise SystemExit(main())
