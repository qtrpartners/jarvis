"""Dedicated AWS canary entrypoint, separate from market-data execution."""

import argparse

from jobs.common.aws_canaries import worker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe-id", required=True)
    args = parser.parse_args()
    try:
        return 0 if worker(args.probe_id) else 1
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
