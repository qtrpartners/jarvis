"""Fixture diagnostics cannot expose arbitrary checkpoint exception text."""

import pytest

from jobs.common.workspaces.models import WorkspaceError
from tests.test_workspaces.checkpoint_hub import checkpoint_failure_code


@pytest.mark.parametrize(
    "message,expected",
    [
        ("workspace checkpoint is busy", "native_lock_busy"),
        ("checkpoint source changed", "source_identity_changed"),
        ("private=/user/source.py token=synthetic-private-value", "other_workspace_error"),
    ],
)
def test_checkpoint_diagnostic_is_a_fixed_code(message, expected):
    assert checkpoint_failure_code(WorkspaceError(message)) == expected
