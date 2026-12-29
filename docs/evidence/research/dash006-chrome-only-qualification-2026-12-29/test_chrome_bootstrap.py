"""Exercise prepare with the HOME created by the native coordinator."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import browser_probe
import mac_profile_trust as trust


@pytest.mark.parametrize("existing_home", [False, True])
def test_prepare_reaches_chrome_and_installs_ca_with_private_home(
    tmp_path, monkeypatch, existing_home
):
    directory, launch, close, installed = fixture(tmp_path, monkeypatch)
    if existing_home:
        (directory / "home").mkdir(mode=0o700)
    result = asyncio.run(trust.prepare(directory, tmp_path / "chrome", "http://local:123"))
    launch.assert_awaited_once()
    close.assert_awaited_once()
    assert len(installed) == 1
    assert result["normal_certificate_validation"] is True
    options = launch.call_args.kwargs
    assert options["env"]["HOME"] == str(directory / "home")
    assert options["chromium_sandbox"] is True
    assert options["ignore_https_errors"] is False


def fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(trust, "__file__", str(tmp_path / "mac_profile_trust.py"))
    directory = tmp_path / "runs" / ("candidate-qualification-macos-" + "a" * 32) / "macos-arm64-chrome"
    directory.mkdir(parents=True, mode=0o700)
    (directory / "client-config.json").write_text(json.dumps({
        "case": directory.name, "base_url": "https://dash005.jarvis.internal",
        "origins": {"alice": "https://alice.dash005.jarvis.internal", "bob": "https://bob.dash005.jarvis.internal"},
    }))
    monkeypatch.setattr(browser_probe, "validate", lambda *_: None)
    page = SimpleNamespace(goto=AsyncMock(), wait_for_timeout=AsyncMock())
    close = AsyncMock()
    context = SimpleNamespace(new_page=AsyncMock(return_value=page), close=close)
    launch = AsyncMock(return_value=context)

    class Runtime:
        async def __aenter__(self):
            return SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=launch))

        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(trust, "async_playwright", Runtime)
    installed = []
    monkeypatch.setattr(trust, "install_ca", lambda *args: installed.append(args))
    return directory, launch, close, installed


@pytest.mark.parametrize("kind", ["symlink", "file", "public", "foreign"])
def test_unsafe_existing_home_rejected_before_browser_launch(tmp_path, monkeypatch, kind):
    directory, launch, _, installed = fixture(tmp_path, monkeypatch)
    home = directory / "home"
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    if kind == "symlink":
        home.symlink_to(outside, target_is_directory=True)
    elif kind == "file":
        home.write_text("preserve")
    else:
        home.mkdir(mode=0o700)
        if kind == "public":
            home.chmod(0o755)
        else:
            monkeypatch.setattr(trust.os, "getuid", lambda: home.lstat().st_uid + 1)
    with pytest.raises(ValueError, match="UnsafeTaskHome"):
        asyncio.run(trust.prepare(directory, tmp_path / "chrome", "http://local:123"))
    launch.assert_not_awaited()
    assert not installed
    assert not list(outside.iterdir())
    if kind == "file":
        assert home.read_text() == "preserve"
