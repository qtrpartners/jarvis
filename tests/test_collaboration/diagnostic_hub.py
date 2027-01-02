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


def observed_get(original):
    previous = None

    async def get(handler, identifier):
        nonlocal previous
        finish = handler.finish

        def observed_finish(result=None):
            nonlocal previous
            if isinstance(result, dict) and "mode" in result:
                account = "rtc_" + identifier
                bot = handler.users.get(account)
                spawner = bot.spawner if bot is not None else None
                state = (
                    result.get("mode") in {"edit"},
                    bool(result.get("url")),
                    bot is not None,
                    bool(spawner and spawner.ready),
                    bool(spawner and spawner.pending),
                    bool(spawner and spawner.server),
                    bool(spawner and spawner.workspace_session),
                    bool(spawner and spawner.collaboration_account),
                    bool(spawner and spawner._check_pending),
                )
                if state != previous:
                    print("WARNING native_collaboration_readiness=" + repr(state), flush=True)
                    previous = state
            return finish(result)

        handler.finish = observed_finish
        try:
            return await original(handler, identifier)
        except web.HTTPError as error:
            state = ("http", error.status_code)
            if state != previous:
                print("WARNING native_collaboration_readiness=" + repr(state), flush=True)
                previous = state
            raise

    return get


def main():
    from jobs.common.collaboration.hub import CollaborationHandler
    from jobs.common.workspaces import hub

    with (
        patch.object(CollaborationHandler, "post", observed_post(CollaborationHandler.post)),
        patch.object(CollaborationHandler, "get", observed_get(CollaborationHandler.get)),
    ):
        hub.main()


if __name__ == "__main__":
    main()
