"""Actual fixture Hub with bounded conflict metadata; preserve every exception."""

import traceback
from unittest.mock import patch

import psycopg
from tornado import web

from jobs.common.workspaces.models import WorkspaceError

STAGES = {
    "snapshot_body",
    "snapshot",
    "live_body",
    "restore_begin",
    "restore_finish",
    "initialize_generation",
    "ensure",
}


def conflict_code(error):
    cause = error.__context__
    stage = "handler_guard"
    if cause is not None:
        for frame, _ in traceback.walk_tb(cause.__traceback__):
            if frame.f_code.co_name in STAGES:
                stage = frame.f_code.co_name
                break
    if isinstance(cause, psycopg.Error):
        kind = "database_error"
        state = cause.sqlstate
    else:
        kind = next(
            (
                name
                for cls, name in (
                    (WorkspaceError, "workspace_error"),
                    (ValueError, "value_error"),
                    (KeyError, "key_error"),
                    (TypeError, "type_error"),
                )
                if isinstance(cause, cls)
            ),
            "handler_guard" if cause is None else "other_exception",
        )
        state = None
    # SQLSTATE is a bounded protocol code, never an error message or query.
    if (
        not isinstance(state, str)
        or len(state) != 5
        or not all(c in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ" for c in state)
    ):
        state = "none"
    return "/".join((stage, kind, state))


def observed_post(original):
    async def post(handler, identifier):
        try:
            return await original(handler, identifier)
        except web.HTTPError as error:
            if error.status_code == 409:
                print("WARNING native_collaboration_failure=" + conflict_code(error), flush=True)
            raise

    return post


def main():
    from jobs.common.collaboration.hub import CollaborationHandler
    from jobs.common.workspaces import hub

    with patch.object(CollaborationHandler, "post", observed_post(CollaborationHandler.post)):
        hub.main()


if __name__ == "__main__":
    main()
