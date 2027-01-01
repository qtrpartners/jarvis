"""Resolve the API login file privately before Airflow can generate/log passwords."""

from __future__ import annotations

import json
import os
from pathlib import Path

from jobs.common.cloud import fetch_secret


def prepare_passwords(env: dict[str, str], directory: Path) -> dict[str, str]:
    reference = env.get("AIRFLOW_API_PASSWORDS_SECRET_ID")
    if not reference:
        return env
    passwords = json.loads(fetch_secret(env["RP_CLOUD"], reference, env))
    if (
        not isinstance(passwords, dict)
        or set(passwords) != {"admin"}
        or any(
            not isinstance(key, str) or not isinstance(value, str) or not value
            for key, value in passwords.items()
        )
    ):
        raise RuntimeError("invalid API password document")
    path = directory / "passwords.json"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(passwords, stream)
    return {
        **env,
        "AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS": "admin:admin",
        "AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE": str(path),
    }


if __name__ == "__main__":
    try:
        runtime = prepare_passwords(dict(os.environ), Path("/run/jarvis-airflow"))
    except Exception:
        raise SystemExit("API login secret initialization failed") from None
    os.execve("/usr/local/bin/entrypoint.sh", ["entrypoint.sh", "api-server"], runtime)
