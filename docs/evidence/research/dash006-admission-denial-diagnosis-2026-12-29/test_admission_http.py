"""Real quota denial through actual StartingAccount and Tornado HTTP dispatch."""

import asyncio
import difflib
import importlib.util
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from jobs.common.dashboard import hub as original_hub
from jobs.common.resources import (
    CATALOG,
    GRACE_SECONDS,
    Admission,
    AdmissionConfig,
    cost_labels,
    resource_class,
)
from tornado.httpclient import AsyncHTTPClient
from tornado.httpserver import HTTPServer
from tornado.netutil import bind_sockets
from tornado.web import Application, RequestHandler

PLAN = Path(__file__).resolve().parent.parent / "chrome-http500-diagnostic-plan"
sys.path.insert(0, str(PLAN))
import exception_observer
from capture_contract import collect


@pytest.mark.parametrize("proposed", [False, True])
def test_real_daily_quota_denial_is500_on_candidate_and503_with_proposed_translation(
    tmp_path, monkeypatch, proposed
):
    source = Path(original_hub.__file__).read_text()
    changed = source.replace(
        "from jobs.common.workspaces.models import WorkspaceConcurrencyError, WorkspaceError",
        "from jobs.common.resources import ResourceError\nfrom jobs.common.workspaces.models import WorkspaceConcurrencyError, WorkspaceError",
    ).replace(
        "        except WorkspaceError:\n            # The native claim serializes the cap",
        "        except (WorkspaceError, ResourceError):\n            # The native claim serializes the cap",
    )
    assert changed != source and "(WorkspaceError, ResourceError)" in changed
    if proposed:
        target = tmp_path / "proposed_dashboard_hub.py"
        target.write_text(changed)
        spec = importlib.util.spec_from_file_location("proposed_dashboard_hub", target)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    else:
        module = original_hub
    ledger = Admission(
        AdmissionConfig.model_validate(
            {
                "state": {"plugin": "sqlite", "path": str(tmp_path / "quota.sqlite")},
                "initialize": True,
            }
        )
    )
    labels = cost_labels(
        "small",
        {
            "RP_ENV": "stage",
            "RP_COST_PROJECT": "synthetic",
            "RP_COST_OWNER": "research",
        },
    )
    charge = resource_class("small")["cpu"] * (
        resource_class("small")["timeout_seconds"] + GRACE_SECONDS
    )
    allowed = CATALOG["daily_cpu_seconds"] // charge
    for _ in range(allowed):
        attempt = ledger.acquire("small", labels)
        ledger.finish(attempt, "failed")
    bot = SimpleNamespace(
        url="https://viewer.invalid/user/app/",
        spawner=SimpleNamespace(
            ready=False, pending=False, workspace_session=None, _spawn_future=None
        ),
    )
    registry = SimpleNamespace(
        account=lambda _: {"release": "fixture"},
        release=lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=1)),
        cold_capacity=lambda _: True,
        sessions=list,
    )
    monkeypatch.setattr(
        module,
        "dashboards",
        lambda: SimpleNamespace(registry=lambda: nullcontext(registry)),
    )
    monkeypatch.setattr(module, "viewer", lambda *_: "app")

    async def sync(*_):
        pass

    async def ready(*_, **kwargs):
        return False

    monkeypatch.setattr(module, "synchronize", sync)
    monkeypatch.setattr(module, "current_viewer_ready", ready)
    monkeypatch.setattr(module, "native_cleanup_pending", lambda *_: False)

    class Context:
        def __init__(self):
            self.db = None
            self.users = {"app": bot}

        async def spawn_single_user(self, _):
            ledger.acquire("small", labels)

    context = Context()

    class Open(RequestHandler):
        async def post(self):
            await module.StartingAccount.start_viewer(context, "demo")
            self.finish("unexpected start")

        def write_error(self, status_code, **kwargs):
            self.finish("controlled response")

    class FakeHub:
        def init_handlers(self):
            self.handlers = [(r"/hub/dashboards/demo", Open)]

    original_dispatch = RequestHandler.send_error
    report = {}

    async def run():
        exception_observer.install_required(
            {"exception_observer": True, "diagnostic_canary": True},
            tmp_path / "controlled-exceptions.json",
            FakeHub,
        )
        fake = FakeHub()
        fake.init_handlers()
        sockets = bind_sockets(0, address="127.0.0.1")
        port = sockets[0].getsockname()[1]
        server = HTTPServer(Application(fake.handlers))
        server.add_sockets(sockets)
        client = AsyncHTTPClient(force_instance=True)
        try:
            canary = await client.fetch(
                "http://127.0.0.1:" + str(port) + exception_observer.CANARY_PATH,
                raise_error=False,
            )
            assert canary.code == 500
            response = await client.fetch(
                "http://127.0.0.1:" + str(port) + "/hub/dashboards/demo",
                method="POST",
                body="",
                raise_error=False,
            )
            assert response.code == (503 if proposed else 500)
            capture = collect(tmp_path)
            real = [x for x in capture["events"] if not x["canary"]]
            if proposed:
                assert real == []
            else:
                assert (
                    len(real) == 1
                    and real[0]["type"] == "ResourceError"
                    and real[0]["method"] == "POST"
                )
                assert any(
                    f["file"] == "resources.py" and f["function"] == "acquire"
                    for f in real[0]["frames"]
                )
                assert any(
                    f["file"] == "hub.py" and f["function"] == "start_viewer"
                    for f in real[0]["frames"]
                )
            report.update(
                scope="local synthetic quota-denial reproduction; original GCP500 not conclusively correlated",
                proposed_translation=proposed,
                HTTP_status=response.code,
                accepted_attempts=allowed,
                charged_cpu_seconds=allowed * charge,
                next_reservation_cpu_seconds=charge,
                daily_cpu_limit=CATALOG["daily_cpu_seconds"],
                quota_and_charges_unchanged=True,
                server_capture=capture,
            )
        finally:
            client.close()
            server.stop()
            await server.close_all_connections()

    try:
        asyncio.run(run())
    finally:
        RequestHandler.send_error = original_dispatch
        ledger.close()
    assert context._starting_account is None
    output = Path(__file__).parent / (
        "proposed503-result.json" if proposed else "candidate500-result.json"
    )
    output.write_text(json.dumps(report, indent=2) + "\n")
    if proposed:
        patch = "".join(
            difflib.unified_diff(
                source.splitlines(True),
                changed.splitlines(True),
                fromfile="a/jobs/common/dashboard/hub.py",
                tofile="b/jobs/common/dashboard/hub.py",
            )
        )
        Path(__file__).with_name("proposed-admission-denial.patch").write_text(patch)
