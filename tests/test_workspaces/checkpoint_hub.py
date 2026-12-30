"""Run the actual fixture Hub with bounded checkpoint failure diagnostics only."""

from unittest.mock import patch

from jobs.common.workspaces.broker import Broker
from jobs.common.workspaces.models import WorkspaceError

CHECKPOINT_FAILURES = {
    "workspace checkpoint is busy": "native_lock_busy",
    "workspace checkpoint session is not running": "session_not_running",
    "unsafe or credential-bearing checkpoint path": "unsafe_source_path",
    "checkpoint requires bounded regular files without links": "source_file_boundary",
    "checkpoint exceeds source ceiling": "source_byte_ceiling",
    "checkpoint source changed": "source_identity_changed",
    "home filesystem boundary missing": "home_mount_missing",
    "home filesystem quota/device mismatch": "home_mount_identity",
}


def checkpoint_failure_code(error):
    # Never publish arbitrary exception text, identities, paths or source bytes.
    return CHECKPOINT_FAILURES.get(str(error), "other_workspace_error")


def main():
    from jobs.common.workspaces import hub

    original = Broker.checkpoint

    def observed(service, username, session):
        try:
            return original(service, username, session)
        except WorkspaceError as error:
            print("WARNING native_checkpoint_failure=" + checkpoint_failure_code(error), flush=True)
            raise

    with patch.object(Broker, "checkpoint", observed):
        hub.main()


if __name__ == "__main__":
    main()
