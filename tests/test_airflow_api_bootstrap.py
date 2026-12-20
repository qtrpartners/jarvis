from __future__ import annotations

import json
import stat
from pathlib import Path

from pytest import MonkeyPatch, raises

from compose import airflow_api_bootstrap


def test_api_password_file_is_private_and_never_printed(
    tmp_path: Path, monkeypatch: MonkeyPatch, capsys
) -> None:
    password = "synthetic-test-value"
    monkeypatch.setattr(
        airflow_api_bootstrap, "fetch_secret", lambda *_: json.dumps({"admin": password})
    )
    env = {"RP_CLOUD": "gcp", "AIRFLOW_API_PASSWORDS_SECRET_ID": "ui-passwords"}

    resolved = airflow_api_bootstrap.prepare_passwords(env, tmp_path)

    path = Path(resolved["AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE"])
    assert json.loads(path.read_text()) == {"admin": password}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert password not in json.dumps(resolved)
    assert password not in str(capsys.readouterr())


def test_api_password_file_refuses_symlinks(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    target = tmp_path / "unrelated"
    target.write_text("unchanged")
    (tmp_path / "passwords.json").symlink_to(target)
    monkeypatch.setattr(airflow_api_bootstrap, "fetch_secret", lambda *_: '{"admin":"test"}')

    with raises(OSError):
        airflow_api_bootstrap.prepare_passwords(
            {"RP_CLOUD": "gcp", "AIRFLOW_API_PASSWORDS_SECRET_ID": "ui-passwords"}, tmp_path
        )
    assert target.read_text() == "unchanged"
