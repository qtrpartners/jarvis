#!/bin/bash
set -euo pipefail
# The immutable source AMI must already contain Docker, SSM, NFS dependencies and
# its host security baseline. No package manager/network fallback at runtime.
command -v docker
command -v mount.nfs4
command -v amazon-ssm-agent
[ "$(uname -m)" = aarch64 ]
printf '%s  /tmp/jarvis-efs-utils.deb\n' "$JARVIS_EFS_SHA" | sha256sum --check --strict
sudo dpkg --install /tmp/jarvis-efs-utils.deb
[ "$(dpkg-query -W -f='${Version}' amazon-efs-utils)" = "$JARVIS_EFS_VERSION" ]
command -v mount.efs
mount.efs --version
sudo install -d -m 0755 /etc/jarvis
python3 - "$JARVIS_EFS_SHA" "$JARVIS_EFS_VERSION" <<'PY' | sudo tee /etc/jarvis/efs-image.json >/dev/null
import json,sys
print(json.dumps({'schema_version':1,'package_sha256':sys.argv[1],
                  'package_version':sys.argv[2],'architecture':'aarch64'}))
PY
