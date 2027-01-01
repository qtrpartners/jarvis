"""Compute a synthetic first result using the existing research preview contract."""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path

from ctl.research.scaffold import initialize
from jobs.common.research.api import preview
from jobs.common.research.fixture import seed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, required=True, help="New directory for this example."
    )
    args = parser.parse_args()
    if os.environ.get("RP_ENV") == "prod":
        parser.error("the synthetic example is development-only")
    destination = args.output.resolve()
    try:
        destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    except FileExistsError:
        parser.error("output already exists; choose a new directory to preserve saved work")
    project = destination / "project"
    initialize(project, "first_result", "local_user")
    values = seed(destination / "synthetic", "first_result", "local_user")
    os.environ.update(values)
    metrics = preview(project, date(2026, 12, 20), seed=17)
    result = {"synthetic": True, "mode": "development_preview", "metrics": metrics}
    (destination / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
