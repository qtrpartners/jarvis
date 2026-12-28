"""Cleanup convergence must prove absence before releasing resources."""

from types import SimpleNamespace

import pytest

from jobs.common.workspaces.broker import Broker
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.network import Networks

errors = pytest.importorskip("docker.errors", reason="requires the workspace optional dependencies")
APIError, NotFound = errors.APIError, errors.NotFound
Response = pytest.importorskip("requests").Response


def conflict(text):
    response = Response()
    response.status_code = 409
    return APIError("owned conflict", response=response, explanation=text)


@pytest.mark.parametrize("concurrent", [False, True])
def test_container_stop_confirms_absence_including_concurrent_removal(concurrent):
    broker = object.__new__(Broker)
    calls = []

    def remove(*, force):
        calls.append("remove")
        if concurrent:
            raise conflict("removal of container is already in progress")

    def get(identifier):
        assert identifier == "owned"
        calls.append("get")
        if calls.count("get") >= 3:
            raise NotFound("gone")
        return SimpleNamespace(remove=remove)

    broker.client = SimpleNamespace(containers=SimpleNamespace(get=get))
    broker.remove_container("owned")
    assert calls[-1] == "get" and calls.count("get") == 3


def test_unrelated_docker_conflict_does_not_release_resources():
    broker = object.__new__(Broker)

    def remove(**_):
        raise conflict("container is paused")

    broker.client = SimpleNamespace(
        containers=SimpleNamespace(get=lambda _: SimpleNamespace(remove=remove))
    )
    with pytest.raises(WorkspaceError, match="unresolved"):
        broker.remove_container("owned")


def test_container_removal_has_a_fixed_deadline(monkeypatch):
    from jobs.common.workspaces import broker as module

    clock = iter([0, 6])
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    broker = object.__new__(Broker)
    broker.client = SimpleNamespace(
        containers=SimpleNamespace(get=lambda _: SimpleNamespace(remove=lambda **_: None))
    )
    with pytest.raises(WorkspaceError, match="unresolved"):
        broker.remove_container("owned")


@pytest.mark.parametrize("firewall_present", [False, True])
def test_missing_network_is_complete_only_when_owned_firewall_is_absent(
    monkeypatch, firewall_present
):
    from jobs.common.workspaces import network as module

    def gone(_):
        raise NotFound("gone")

    service = Networks(SimpleNamespace(networks=SimpleNamespace(get=gone)), None)
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=0 if firewall_present else 1),
    )
    if firewall_present:
        with pytest.raises(WorkspaceError, match="firewall cleanup"):
            service.remove(SimpleNamespace(hub="owned", username="viewer"))
    else:
        service.remove(SimpleNamespace(hub="owned", username="viewer"))
