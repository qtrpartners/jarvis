"""Real Docker exec framing, exact UID kernel and native non-replaying cleanup."""

import hashlib
import os
import time
from contextlib import suppress

import pytest

from jobs.common.agents import kernel
from jobs.common.agents.action_models import AgentActionApproval
from jobs.common.agents.actions import Actions
from jobs.common.projects.models import ProjectError
from tests.test_agents.test_kernel import prepared_kernel

pytestmark = [
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_AGENT_DOCKER") != "1",
        reason="explicit bounded synthetic Docker kernel fixture required",
    ),
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.parametrize("workspace", ["agent_kernel"], indirect=True),
]

BOOTSTRAP = """
import json,os,sys,time
from pathlib import Path
from jupyter_client import KernelManager
uid=int(sys.argv[1]); identifier=sys.argv[2]
os.setgroups([]);os.setgid(uid);os.setuid(uid)
for name in ['/home/workspace','/tmp/jupyter-runtime']:
 p=Path(name);p.mkdir(exist_ok=True);p.chmod(0o700)
os.environ.clear();os.environ.update(PATH='/opt/venv/bin:/usr/bin:/bin',
 HOME='/home/workspace',JUPYTER_RUNTIME_DIR='/tmp/jupyter-runtime',
 IPYTHONDIR='/tmp/ipython',LANG='C.UTF-8',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
Path('/home/workspace/study.py').write_text(sys.argv[3])
manager=KernelManager(connection_file='/tmp/jupyter-runtime/kernel-'+identifier+'.json')
manager.start_kernel(cwd='/home/workspace',stdout=open(os.devnull,'w'),stderr=open(os.devnull,'w'))
client=manager.blocking_client();client.start_channels();client.wait_for_ready(timeout=5)
print('SYNTHETIC_KERNEL_READY',flush=True)
while True:time.sleep(1)
"""


@pytest.mark.parametrize(
    "agents,case",
    [
        ({"code": "import time\ntime.sleep(0.8)\nanswer = 42\n"}, case)
        for case in ("success", "changed_source", "lost_reply", "revoked")
    ]
    + [
        ({"code": "while True:\n    pass\n"}, "timeout"),
        ({"code": "print('PRIVATE_KERNEL_OUTPUT_CANARY' * 10000)\n"}, "output_bound"),
    ],
    indirect=["agents"],
)
def test_real_docker_execution_and_uncertain_cleanup(agents, monkeypatch, case):
    from docker.client import DockerClient
    from docker.errors import NotFound

    f = agents
    token, request, receipt, _, actions = prepared_kernel(f)
    grant = f["service"].context(token).grant
    endpoint = os.environ.get("JARVIS_TEST_AGENT_DOCKER_SOCKET", "unix:///var/run/docker.sock")
    assert endpoint.startswith("unix:///")
    client = DockerClient(base_url=endpoint, timeout=5)
    policy, user = f["workspace_policy"], f["workspace_users"]["alice"]
    container = client.containers.run(
        policy.image,
        ["-I", "-c", BOOTSTRAP, str(user.uid), request.data.kernel, request.data.code],
        entrypoint="python",
        user="0:0",
        detach=True,
        network_mode="none",
        read_only=True,
        mem_limit=2 * 1024**3,
        memswap_limit=2 * 1024**3,
        cpu_period=100000,
        cpu_quota=100000,
        pids_limit=policy.pids,
        cap_drop=["ALL"],
        cap_add=["SETUID", "SETGID", "KILL"],
        security_opt=["no-new-privileges:true"],
        tmpfs={
            "/home/workspace": f"size=32m,uid={user.uid},gid={user.uid},mode=0700",
            "/tmp": "size=128m,mode=1777",
            "/scratch": "size=1m",
        },
        labels={
            "com.jarvis.task": "team003-editing-20270102",
            "jarvis.workspace.hub": grant.binding.hub,
            "jarvis.workspace.user": grant.binding.human,
            "jarvis.workspace.session": grant.binding.session,
            "jarvis.workspace.kind": "server",
        },
    )
    try:
        end = time.monotonic() + 15
        while b"SYNTHETIC_KERNEL_READY" not in container.logs(tail=1):
            container.reload()
            assert container.attrs["State"]["Running"], container.logs(tail=8).decode()
            assert time.monotonic() < end, container.logs(tail=8).decode()
            time.sleep(0.05)
        with f["service"].registry() as native:
            native.update(grant.binding.session, status="running", container=container.id)
        probe = container.exec_run(
            ["python", "-I", "/usr/local/libexec/jarvis-agent-kernel.py"],
            user=f"{user.uid}:{user.uid}",
        )
        assert probe.exit_code == 0 and probe.output.startswith(b"{"), probe

        def local_client(**kwargs):
            assert kwargs == {"base_url": "unix:///var/run/docker.sock", "timeout": 5}
            return DockerClient(base_url=endpoint, timeout=5)

        monkeypatch.setattr("docker.client.DockerClient", local_client)
        if case == "changed_source":
            result = container.exec_run(
                [
                    "python",
                    "-I",
                    "-c",
                    "from pathlib import Path;"
                    "Path('/home/workspace/study.py').write_text('answer = 99\\n')",
                ],
                user=f"{user.uid}:{user.uid}",
            )
            assert result.exit_code == 0
        if case == "lost_reply":

            def lost(_):
                raise OSError("synthetic lost response after actual execution")

            monkeypatch.setattr(kernel, "payload", lost)

        class ActualEffect:
            calls = 0
            errors = []

            def preflight(self, current, kind):
                assert kind == "kernel.execute" and current.policy.kernel is not None
                from jobs.common.agents.executor import Executor

                Executor(f["service"]).preflight(current, kind)

            def perform(self, current, current_user, proposal, guard, *, digest):
                self.calls += 1
                checks = 0

                def current_guard():
                    nonlocal checks
                    checks += 1
                    if case == "revoked" and checks == 5:
                        f["owner"].execute(
                            "UPDATE agent_grant SET revoked=TRUE WHERE id=%s",
                            (current.id,),
                        )
                        f["owner"].commit()
                    guard()

                try:
                    return kernel.execute(
                        f["service"], current, current_user, proposal, current_guard, digest
                    )
                except Exception as error:
                    self.errors.append(error)
                    raise

        effect = ActualEffect()
        actions = Actions(f["service"], executor=effect)
        actions.approve(
            "alice",
            "test_project",
            receipt.id,
            AgentActionApproval(request_sha256=receipt.request_sha256),
        )
        if case in {"success", "changed_source"}:
            result = actions.perform(token, receipt.id)
            if effect.errors:
                raise effect.errors[0]
            assert result.state == ("complete" if case == "success" else "failed"), result.result
            assert actions.perform(token, receipt.id) == result
            assert effect.calls == 1
            if case == "success":
                assert result.result["kernel"] == request.data.kernel
                assert len(result.result["output_sha256"]) == hashlib.sha256().digest_size * 2
        else:
            with suppress(ProjectError):
                actions.perform(token, receipt.id)
            retained = actions.human("alice", "test_project", receipt.id)
            assert "PRIVATE_KERNEL_OUTPUT_CANARY" not in retained.receipt.model_dump_json()
            if case in {"timeout", "output_bound"} and retained.receipt.state == "failed":
                assert retained.receipt.result["code"] == "cancelled"
                assert actions.perform(token, receipt.id) == retained.receipt
                assert effect.calls == 1
                return
            with pytest.raises(NotFound):
                client.containers.get(container.id)
            assert retained.receipt.state == "uncertain"
            with pytest.raises(ProjectError):
                actions.perform(token, receipt.id)
            assert effect.calls == 1
            from jobs.common.agents.action_models import AgentKernelReconcile

            resolved = actions.resolve_kernel(
                "alice",
                "test_project",
                receipt.id,
                AgentKernelReconcile(
                    request_sha256=receipt.request_sha256, confirm_stopped_session=True
                ),
            )
            assert resolved.state == "failed"
    finally:
        with suppress(NotFound):
            client.containers.get(container.id).remove(force=True)
        client.close()
