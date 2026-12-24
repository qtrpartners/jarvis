"""Safe diagnostics for ACL operations on generated empty test files only."""
import platform
import subprocess

import pytest


@pytest.fixture(autouse=True)
def windows_acl_diagnostics(monkeypatch):
    if platform.system() != "Windows":
        return
    actual = subprocess.run

    def run(args, **kwargs):
        try:
            result = actual(args, **kwargs)
        except subprocess.CalledProcessError as error:
            if args[0].lower().endswith("powershell.exe"):
                pytest.fail("Windows ACL helper failed: " + str(error.stderr))
            raise
        if args[0].lower().endswith("powershell.exe") and result.returncode:
            # The static ACL helper never reads payload contents. These tests
            # operate only on generated synthetic files in the test directory.
            pytest.fail("Windows ACL helper failed: " + str(result.stderr))
        return result

    monkeypatch.setattr(subprocess, "run", run)
