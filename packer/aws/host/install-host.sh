#!/bin/bash
set -euo pipefail
[ "$(uname -m)" = x86_64 ]
command -v amazon-ssm-agent
printf '%s  /tmp/jarvis-host-packages.tar\n' "$JARVIS_BUNDLE_SHA" | sha256sum --check --strict
bundle_root=$(mktemp -d /tmp/jarvis-host-packages.XXXXXX)
export JARVIS_BUNDLE_ROOT="$bundle_root"
python3 - <<'PY'
import os, pathlib, shutil, tarfile
root = pathlib.Path(os.environ['JARVIS_BUNDLE_ROOT'])
with tarfile.open('/tmp/jarvis-host-packages.tar') as archive:
    members = archive.getmembers()
    if len(members) > 10000 or sum(m.size for m in members) > 2 * 1024**3:
        raise ValueError('package bundle exceeds limits')
    for member in members:
        path = pathlib.PurePosixPath(member.name)
        if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
            raise ValueError('unsafe package bundle member')
        target = root.joinpath(*path.parts)
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, target.open('xb') as output:
                shutil.copyfileobj(source, output)
PY
cd "$bundle_root"
sha256sum --check --strict SHA256SUMS
# All dependencies must be in the reviewed archive. No repository/network fallback.
# Disabling plugins also prevents AL2023's release-info request.
sudo dnf --noplugins install --disablerepo='*' -y ./packages/*.rpm
sudo install -d -m 0755 /usr/local/lib/docker/cli-plugins
sudo install -m 0755 docker-compose /usr/local/lib/docker/cli-plugins/docker-compose
unzip -q awscliv2.zip -d aws-cli-install
sudo ./aws-cli-install/aws/install --install-dir /usr/local/aws-cli --bin-dir /usr/local/bin --update
sudo install -d -m 0755 /etc/docker /etc/jarvis /opt/research
printf '%s\n' '{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"3"}}' | sudo tee /etc/docker/daemon.json >/dev/null
sudo systemctl enable --now docker amazon-ssm-agent
python3 - <<'PY' | sudo tee /etc/jarvis/host-image.json >/dev/null
import json, os, pathlib, subprocess
manifest = json.loads(pathlib.Path('manifest.json').read_text())
assert manifest['schema_version'] == 1 and manifest['architecture'] == 'x86_64'
for package, expected in manifest['rpm_versions'].items():
    actual = subprocess.check_output(['rpm','-q','--qf','%{VERSION}-%{RELEASE}.%{ARCH}',package],text=True)
    assert actual == expected, 'installed package version mismatch'
assert subprocess.check_output(['docker','compose','version','--short'],text=True).strip() == manifest['compose_version']
assert subprocess.check_output(['/usr/local/bin/aws','--version'],text=True).startswith('aws-cli/' + manifest['aws_cli_version'] + ' ')
manifest.update(source_commit=os.environ['JARVIS_SOURCE_COMMIT'], source_ami=os.environ['JARVIS_SOURCE_AMI'], bundle_sha256=os.environ['JARVIS_BUNDLE_SHA'])
print(json.dumps(manifest,sort_keys=True))
PY
sudo systemctl is-active --quiet docker amazon-ssm-agent
docker compose version
/usr/local/bin/aws --version
