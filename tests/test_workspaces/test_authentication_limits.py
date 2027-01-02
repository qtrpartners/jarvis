"""The maintained PAM callbacks retain credentials/session behavior and owned inputs."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

pytest.importorskip("dockerspawner")
pytest.importorskip("oauthenticator")

from jupyterhub import auth

from jobs.common.workspaces.hub import IndividualPAM


def test_actual_maintained_pam_callbacks_keep_hub_objects_on_the_loop(monkeypatch):
    main, calls = threading.get_ident(), []

    class PAMError(Exception):
        pass

    def authenticate(username, password, **kwargs):
        assert threading.get_ident() != main
        calls.append(("authenticate", username, password))
        if password == "denied-fixture":
            raise PAMError("synthetic denial")

    def action(name):
        def invoke(username, **kwargs):
            assert threading.get_ident() != main
            calls.append((name, username))

        return invoke

    monkeypatch.setattr(
        auth,
        "pamela",
        SimpleNamespace(
            authenticate=authenticate,
            check_account=action("account"),
            PAMError=PAMError,
            open_session=action("open"),
            close_session=action("close"),
        ),
    )
    authenticator = IndividualPAM(open_sessions=True)

    class HubUser:
        @property
        def name(self):
            assert threading.get_ident() == main
            return "alice"

    handler = SimpleNamespace(request=SimpleNamespace(remote_ip="127.0.0.1"))

    async def run():
        assert (
            await authenticator.authenticate(
                handler, {"username": "alice", "password": "fixture-only"}
            )
            == "alice"
        )
        assert (
            await authenticator.authenticate(
                handler, {"username": "alice", "password": "denied-fixture"}
            )
            is None
        )
        await authenticator.pre_spawn_start(HubUser(), object())
        await authenticator.post_spawn_stop(HubUser(), object())

    try:
        asyncio.run(run())
        assert calls == [
            ("authenticate", "alice", "fixture-only"),
            ("account", "alice"),
            ("authenticate", "alice", "denied-fixture"),
            ("open", "alice"),
            ("close", "alice"),
        ]
    finally:
        authenticator.executor.shutdown(wait=True)
