"""Bounded metadata probes after failure; never execute code or qualify a kernel."""

import json
import time
import uuid
from contextvars import ContextVar
from urllib.parse import urlsplit, urlunsplit

from tests.test_workspaces.kernel_readiness import KernelReadiness

failure_observer = ContextVar("native_kernel_failure_observer", default=None)
transport_observer = ContextVar("native_kernel_transport_observer", default=None)


def record_transport(event):
    observer = transport_observer.get()
    if observer is not None:
        observer(event)


def capture_failure(server, token, kernel):
    observer = failure_observer.get()
    if observer is not None:
        try:
            observer(server, token, kernel)
        except Exception as error:
            # A failed observation must preserve the original test failure.
            return {"observer_error": type(error).__name__}
    return None


def metadata_probe(server, token, kernel, *, backend=None, budget=4):
    """Compare a fresh Hub connection with its exact owned backend, using auth."""
    import websocket

    parsed = urlsplit(server)
    address = urlunsplit(
        (
            "ws",
            backend or parsed.netloc,
            parsed.path.rstrip("/") + "/api/kernels/" + kernel + "/channels",
            "session_id=" + uuid.uuid4().hex,
            "",
        )
    )
    connection = None
    started = time.monotonic()
    result = {"connected": False, "shell_reply": False, "control_reply": False}
    readiness = KernelReadiness()
    probes = {}
    try:
        connection = websocket.create_connection(
            address,
            timeout=budget,
            header=["Authorization: token " + token],
            origin=server.rstrip("/"),
            host=parsed.netloc,
            http_no_proxy=["*"],
        )
        result["connected"] = True
        for channel in ("shell", "control"):
            identifier = uuid.uuid4().hex
            probes[identifier] = channel
            readiness.probes.add(identifier)
            connection.send(
                json.dumps(
                    {
                        "header": {
                            "msg_id": identifier,
                            "username": "fixture",
                            "session": identifier,
                            "msg_type": "kernel_info_request",
                            "version": "5.3",
                        },
                        "parent_header": {},
                        "metadata": {},
                        "channel": channel,
                        "content": {},
                        "buffers": [],
                    }
                )
            )
        while time.monotonic() - started < budget:
            connection.settimeout(min(1, budget - (time.monotonic() - started)))
            try:
                value = json.loads(connection.recv())
            except websocket.WebSocketTimeoutException:
                continue
            readiness.observe(value)
            channel = probes.get(value.get("parent_header", {}).get("msg_id"))
            if (
                channel
                and value.get("channel") == channel
                and value.get("header", {}).get("msg_type") == "kernel_info_reply"
            ):
                result[channel + "_reply"] = True
            if result["shell_reply"] and result["control_reply"]:
                break
    except Exception as error:
        result["error"] = type(error).__name__
    finally:
        if connection is not None:
            connection.close(timeout=1)
    result["readiness"] = readiness.diagnostic()
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


# Executed only in the matched synthetic fixture container; no command lines,
# connection files, environment, credentials or user contents leave the process.
RESOURCE_SNAPSHOT = """
import json,pathlib,collections,signal
signal.alarm(3)
root=pathlib.Path('/sys/fs/cgroup');result={}
for filename in ['pids.current','pids.max','pids.events','memory.events','cpu.stat']:
 p=root/filename
 if p.exists():
  text=p.read_text().strip()
  if filename in ['pids.current','pids.max']:
   result[filename]=int(text) if text.isdigit() else 'max'
  else:result[filename]={k:int(v) for k,v in (line.split() for line in text.splitlines())}
groups=collections.defaultdict(lambda:{'processes':0,'threads':0,'fds':0,'states':{}})
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  command=(p/'cmdline').read_bytes().split(b'\\0')
  kind='kernel' if b'ipykernel_launcher' in command else 'other'
  status=dict(line.split(':',1) for line in (p/'status').read_text().splitlines())
  g=groups[kind];g['processes']+=1;g['threads']+=int(status['Threads'])
  g['fds']+=len(list((p/'fd').iterdir()))
  state=status['State'].strip().split()[0]
  g['states'][state]=g['states'].get(state,0)+1
 except (OSError,KeyError,ValueError):pass
result['process_groups']=dict(groups)
print(json.dumps(result,sort_keys=True))
"""
