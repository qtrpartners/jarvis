"""Cancel a real candidate and bound a reviewed hanging notebook in the actual image."""

import base64
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from docker.errors import NotFound

from jobs.common.workspaces.models import WorkspaceError
from tests.test_dashboard.native_worker import NOTEBOOK, manifest
from tests.test_workspaces.test_linux import wait_for


def qualify(f, service, review, evidence):
    request = uuid.uuid4().hex
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(service.publish, f["app"].owner, f["app"].id, review, 1, request)

        def running():
            if future.done():
                future.result()
                raise AssertionError("candidate completed before cancellation fault")
            try:
                container = service.broker.client.containers.get(service.name(request))
                container.reload()
                return container.attrs["State"]["Running"]
            except NotFound:
                return False

        wait_for(running, timeout=120)
        started = time.monotonic()
        service.call(
            "SELECT dashboard_candidate_cancel(%s,%s,%s,%s)",
            (f["app"].hub, f["app"].owner, f["app"].id, request),
        )
        with pytest.raises(WorkspaceError, match="previous release retained"):
            future.result(timeout=30)
        evidence["candidate_cancellation_seconds"] = time.monotonic() - started
        assert evidence["candidate_cancellation_seconds"] <= 30

    hanging = NOTEBOOK.replace(
        "dashboard = context()", "import time\n    time.sleep(180)\n    dashboard = context()"
    )
    sealed = manifest(f, hanging)
    release = f["release"].model_copy(
        update={
            "manifest": sealed,
            "source": {
                name: base64.b64encode((f["project"] / name).read_bytes()).decode()
                for name in sealed.code.source_files
            },
        }
    )
    with f["publisher"]() as author:
        identifier = author.prepare(release, "dashboard_retention_v1")
    with f["publisher"]("ops") as reviewer:
        hung_review = reviewer.review(identifier)
    started = time.monotonic()
    with pytest.raises(WorkspaceError, match="previous release retained"):
        service.publish(f["app"].owner, f["app"].id, hung_review, 1, uuid.uuid4().hex)
    evidence["hanging_candidate_seconds"] = time.monotonic() - started
    assert evidence["hanging_candidate_seconds"] <= 150  # 120 cold + existing 30 termination
    assert service.status(f["app"].owner, f["app"].id)["version"] == 1
