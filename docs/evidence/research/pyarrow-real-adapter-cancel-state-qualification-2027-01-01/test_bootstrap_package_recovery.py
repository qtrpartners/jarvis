"""Recorded package GET timeout recovery; no installation or weakening of pins."""

import hashlib
import importlib
import subprocess

import pytest

download_package = importlib.import_module("bootstrap_guest").download_package

DATA = b"fixture-pinned-package"


def package():
    return {
        "name": "containerd.io",
        "size": 100,
        "sha256": hashlib.sha256(DATA).hexdigest(),
        "url": "https://download.docker.com/fixture.deb",
    }


def test_recorded_exit28_recovers_once_with_remaining_budget_and_fresh_partial(
    tmp_path,
):
    target = tmp_path / "containerd.io.deb"
    clock = [0.0]
    calls = []

    def run(args, timeout):
        calls.append((args, timeout))
        if len(calls) == 1:
            target.write_bytes(b"partial")
            clock[0] += 10
            raise subprocess.CalledProcessError(28, args)
        assert not target.exists()
        target.write_bytes(DATA)
        clock[0] += 0.5

    proof = download_package(package(), target, runner=run, clock=lambda: clock[0])
    assert proof["attempts"] == 2 and proof["checksum_verified"]
    assert calls[0][1] == 190 and calls[1][1] == 180
    assert [float(a[a.index("--max-time") + 1]) for a, _ in calls] == [180, 170]
    assert all(
        a[-1] == package()["url"] and a[a.index("--max-filesize") + 1] == "100"
        for a, _ in calls
    )
    assert all("--insecure" not in a and "--retry" not in a for a, _ in calls)


@pytest.mark.parametrize("code", [7, 22, 23, 35, 60])
def test_other_transfer_HTTP_write_and_certificate_failures_are_terminal(
    tmp_path, code
):
    calls = []

    def run(args, timeout):
        calls.append(args)
        raise subprocess.CalledProcessError(code, args)

    with pytest.raises(subprocess.CalledProcessError):
        download_package(package(), tmp_path / "p", runner=run)
    assert len(calls) == 1


@pytest.mark.parametrize("elapsed", [180, 189])
def test_exhausted_budget_never_allows_second_transfer(tmp_path, elapsed):
    clock = [0]
    calls = []

    def run(args, timeout):
        calls.append(args)
        clock[0] += elapsed
        raise subprocess.CalledProcessError(28, args)

    with pytest.raises(subprocess.CalledProcessError):
        download_package(package(), tmp_path / "p", runner=run, clock=lambda: clock[0])
    assert len(calls) == 1


def test_second_timeout_is_terminal(tmp_path):
    calls = []

    def run(args, timeout):
        calls.append(args)
        raise subprocess.CalledProcessError(28, args)

    with pytest.raises(subprocess.CalledProcessError):
        download_package(package(), tmp_path / "p", runner=run)
    assert len(calls) == 2


def test_outer_process_timeout_is_not_retried(tmp_path):
    calls = []

    def run(args, timeout):
        calls.append(args)
        raise subprocess.TimeoutExpired(args, timeout)

    with pytest.raises(subprocess.TimeoutExpired):
        download_package(package(), tmp_path / "p", runner=run)
    assert len(calls) == 1


def test_bad_checksum_never_produces_a_receipt_or_retry(tmp_path):
    target = tmp_path / "p"
    calls = []

    def run(args, timeout):
        calls.append(args)
        target.write_bytes(b"corrupt")

    with pytest.raises(ValueError, match="checksum"):
        download_package(package(), target, runner=run)
    assert len(calls) == 1


def test_late_success_cannot_authorize_installation(tmp_path):
    target = tmp_path / "p"
    clock = [0]

    def run(args, timeout):
        target.write_bytes(DATA)
        clock[0] = 181

    with pytest.raises(TimeoutError, match="budget"):
        download_package(package(), target, runner=run, clock=lambda: clock[0])


@pytest.mark.parametrize("kind", ["existing", "symlink"])
def test_existing_or_linked_targets_are_not_overwritten(tmp_path, kind):
    target = tmp_path / "p"
    victim = tmp_path / "victim"
    victim.write_bytes(b"preserve")
    target.write_bytes(b"preserve") if kind == "existing" else target.symlink_to(victim)
    with pytest.raises(ValueError, match="new"):
        download_package(
            package(), target, runner=lambda *a, **k: pytest.fail("must not transfer")
        )
    assert victim.read_bytes() == b"preserve"


def test_linked_partial_is_not_followed_or_removed(tmp_path):
    target = tmp_path / "p"
    victim = tmp_path / "victim"
    victim.write_bytes(b"preserve")

    def run(args, timeout):
        target.symlink_to(victim)
        raise subprocess.CalledProcessError(28, args)

    with pytest.raises(ValueError, match="partial"):
        download_package(package(), target, runner=run)
    assert target.is_symlink() and victim.read_bytes() == b"preserve"
