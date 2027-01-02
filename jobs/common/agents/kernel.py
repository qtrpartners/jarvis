"""One approved designated kernel; fixed transport and metadata-only receipts."""

import json
import re
import socket
import time

from jobs.common.agents.executor import EffectNotStarted, EffectResult
from jobs.common.agents.models import source_path
from jobs.common.projects.models import ProjectUnavailable
from jobs.common.resources import resource_class
from jobs.common.workspaces.broker import Broker


def approved_code(raw, path, cell):
    source_path(path)
    if path.lower().endswith(".ipynb"):
        value = json.loads(raw)
        if (
            type(cell) is not int
            or cell >= len(value["cells"])
            or value["cells"][cell]["cell_type"] != "code"
        ):
            raise ValueError("select one exact code cell")
        code = "".join(value["cells"][cell]["source"])
    elif path.lower().endswith(".py") and cell is None:
        code = raw.decode("utf-8")
    else:
        raise ValueError("unsupported exact kernel source")
    if not 1 <= len(code.encode()) <= 64000:
        raise ValueError("kernel code bound")
    return code


def validate_container(container, grant, policy):
    container.reload()
    labels, cfg = container.labels, container.attrs
    host = cfg["HostConfig"]
    shape = resource_class(policy.resource)
    if (
        labels.get("jarvis.workspace.hub") != grant.binding.hub
        or labels.get("jarvis.workspace.user") != grant.binding.human
        or labels.get("jarvis.workspace.session") != grant.binding.session
        or not cfg["State"]["Running"]
        or container.image.id != policy.image_digest
        or cfg["Config"]["User"] != "0:0"
        or not host.get("ReadonlyRootfs")
        or host.get("Privileged")
        or host.get("Memory") != shape["memory_gib"] * 1024**3
        or host.get("MemorySwap") != host.get("Memory")
        or host.get("PidsLimit") != policy.pids
        or host.get("CpuQuota") != shape["cpu"] * 100000
        or host.get("CpuPeriod") != 100000
        or "ALL" not in host.get("CapDrop", [])
        or {v.removeprefix("CAP_") for v in host.get("CapAdd", [])} != {"SETUID", "SETGID", "KILL"}
        or not any(v.startswith("no-new-privileges") for v in host.get("SecurityOpt", []))
        or host.get("PortBindings")
        or host.get("NetworkMode") == "host"
        or host.get("RestartPolicy", {}).get("Name") not in {"", "no"}
        or any(
            mount["Destination"] not in {"/home/workspace", "/run/workspace", "/tmp", "/scratch"}
            for mount in cfg["Mounts"]
        )
        or set(host.get("Tmpfs", {})) - {"/home/workspace", "/tmp", "/scratch"}
    ):
        raise EffectNotStarted("dedicated workspace container identity or bounds changed")


def payload(raw):
    data = bytearray()
    while raw:
        if len(raw) < 8 or raw[0] != 1 or raw[1:4] != b"\x00\x00\x00":
            raise ValueError("invalid fixed worker frame")
        count = int.from_bytes(raw[4:8], "big")
        if not 0 <= count <= 4096 or len(raw) < 8 + count:
            raise ValueError("invalid fixed worker frame")
        data.extend(raw[8 : 8 + count])
        raw = raw[8 + count :]
    if len(data) > 4096:
        raise ValueError("fixed worker reply bound")
    result = json.loads(data)
    if set(result) != {"state", "execution_id", "output_sha256"} or result["state"] not in {
        "complete",
        "failed",
        "cancelled",
        "unavailable",
        "interruption_unconfirmed",
    }:
        raise ValueError("invalid fixed worker receipt")
    identifier, digest = result["execution_id"], result["output_sha256"]
    if identifier is not None and (
        not isinstance(identifier, str)
        or re.fullmatch(r"[A-Za-z0-9_:-]{1,200}", identifier) is None
    ):
        raise ValueError("invalid execution identity")
    if digest is not None and (
        not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
    ):
        raise ValueError("invalid execution digest")
    if result["state"] in {"complete", "failed", "cancelled"} and (
        identifier is None or digest is None
    ):
        raise ValueError("incomplete execution receipt")
    return result


def execute(service, grant, user, proposal, guard, digest):
    from docker.client import DockerClient

    data = proposal.data
    if grant.policy.kernel is None or data.kernel != grant.policy.kernel.id:
        raise EffectNotStarted("unapproved kernel")
    guard()
    with service.registry() as native:
        _, policy = native.user(user.username)
        session = native.db.execute(
            "SELECT container_id,status FROM workspace_session "
            "WHERE id=%s AND hub=%s AND username=%s",
            (grant.binding.session, service.config.hub, user.username),
        ).fetchone()
    if not session or session[1] != "running" or not session[0]:
        raise EffectNotStarted("dedicated workspace unavailable")
    client = DockerClient(base_url="unix:///var/run/docker.sock", timeout=5)
    started = False
    wrapper = None
    phase = "container"

    def stop_owned():
        if not Broker(service.config, service.env, client=client).finish(
            {"id": grant.binding.session}, reason="revoked", checkpoint=False
        ):
            raise ProjectUnavailable("owned cancellation cleanup unresolved")

    try:
        container = client.containers.get(session[0])
        validate_container(container, grant, policy)
        guard()
        phase = "attach"
        created = client.api.exec_create(
            container.id,
            ["python", "-I", "/usr/local/libexec/jarvis-agent-kernel.py"],
            user=f"{user.uid}:{user.uid}",
            stdin=True,
            stdout=True,
            stderr=False,
            workdir="/tmp",
            tty=False,
        )
        wrapper = client.api.exec_start(created["Id"], socket=True)
        transport = getattr(wrapper, "_sock", wrapper)
        transport.settimeout(0.25)
        message = {k: v for k, v in data.model_dump(mode="json").items() if k != "kind"}
        raw = json.dumps(message, separators=(",", ":"), allow_nan=False).encode()
        if len(raw) > 128000:
            raise EffectNotStarted("approved execution request bound")
        guard()
        started = True
        phase = "send"
        transport.sendall(raw)
        transport.shutdown(socket.SHUT_WR)
        expires = time.monotonic() + data.seconds + 8
        observed = bytearray()
        checked_at = 0.0
        phase = "receive"
        while time.monotonic() < expires:
            if time.monotonic() - checked_at >= 0.5:
                guard()
                checked_at = time.monotonic()
            try:
                chunk = transport.recv(4097 - len(observed))
            except TimeoutError:
                continue
            if not chunk:
                break
            observed.extend(chunk)
            if len(observed) > 4096:
                raise ValueError("fixed worker reply bound")
        else:
            raise TimeoutError
        phase = "receipt"
        result = payload(bytes(observed))
        if result["state"] == "interruption_unconfirmed":
            stop_owned()
            return EffectResult("uncertain", {"code": "workspace_stopped_after_unconfirmed_cancel"})
        if result["state"] == "unavailable":
            return EffectResult("failed", {"code": "kernel_precondition_changed"})
        guard()
        return EffectResult(
            "complete" if result["state"] == "complete" else "failed",
            {
                "kernel": data.kernel,
                "execution_id": result["execution_id"],
                "output_sha256": result["output_sha256"],
                "code": result["state"],
            },
        )
    except EffectNotStarted:
        raise
    except Exception as error:
        if started:
            stop_owned()
            return EffectResult(
                "uncertain", {"code": "workspace_stopped_after_unknown_execution", "phase": phase}
            )
        raise EffectNotStarted("kernel preconditions unavailable") from error
    finally:
        if wrapper is not None:
            wrapper.close()
        client.close()
