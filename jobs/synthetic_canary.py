"""Dedicated bounded synthetic worker; no business harness or market-data access."""

import argparse

from jobs.common.canaries import worker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe-id", required=True)
    args = parser.parse_args()
    try:
        ok = worker(args.probe_id)
    except Exception:
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
