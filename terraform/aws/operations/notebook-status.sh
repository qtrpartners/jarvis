#!/bin/sh
set -eu
# Only the single configured Compose notebook service is inspected. No secrets,
# notebook content, kernel variables or user-provided shell parameters escape.
container=$(docker ps --filter label=com.docker.compose.service=jupyter --format '{{.ID}}')
test "$(printf '%s\n' "$container" | wc -l | tr -d ' ')" = 1
case "$container" in ''|*[!a-f0-9]*) exit 1;; esac
docker exec "$container" python -c '
import json,urllib.request
from jupyter_server.serverapp import list_running_servers
servers=list(list_running_servers())
assert len(servers)==1
server=servers[0]
request=urllib.request.Request("http://127.0.0.1:8888/api/status")
if server.get("token"):request.add_header("Authorization","token "+server["token"])
try:
 with urllib.request.urlopen(request,timeout=10) as response:
  value=json.loads(response.read(65537))
 assert "kernels" in value and "connections" in value
except Exception:raise SystemExit("NOTEBOOK_UNAVAILABLE") from None
print("JARVIS_NOTEBOOK_READY")
'
