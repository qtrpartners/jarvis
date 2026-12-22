"""CLI compatibility for the installed research source-input review guard."""

from jobs.common.research.source_guard import check, main, violations

__all__ = ["check", "main", "violations"]

if __name__ == "__main__":
    raise SystemExit(main())
