#!/usr/bin/env bash
set -euo pipefail

source /etc/os-release
[[ "$ID" == "debian" && "$VERSION_ID" == "12" ]]
test -r /etc/jarvis-host-image.json
test -d /opt/research
test "$(stat -c '%a' /opt/research)" = "755"
test -x /usr/local/sbin/jarvis-compose
test -x /usr/local/sbin/jarvis-notebook-storage
test -r /etc/systemd/system/jarvis-compose@.service
test -r /etc/systemd/system/jarvis-notebook-storage.service
test -r /etc/systemd/system/jarvis-compose@notebook.service.d/storage.conf
bash -n /usr/local/sbin/jarvis-compose
bash -n /usr/local/sbin/jarvis-notebook-storage
command -v mkfs.ext4 >/dev/null
systemd-analyze verify /etc/systemd/system/jarvis-compose@.service
systemd-analyze verify /etc/systemd/system/jarvis-notebook-storage.service
[[ "$(systemctl show --property=Wants --value jarvis-compose@control.service)" != *jarvis-notebook-storage.service* ]]
[[ "$(systemctl show --property=Wants --value jarvis-compose@feed.service)" != *jarvis-notebook-storage.service* ]]
[[ "$(systemctl show --property=Requires --value jarvis-compose@notebook.service)" == *jarvis-notebook-storage.service* ]]
test "$(systemctl is-enabled jarvis-compose@control.service 2>/dev/null || true)" = "disabled"
test "$(systemctl is-enabled jarvis-notebook-storage.service)" = "enabled"

# Exercise the actual preparation unit's sandbox with a disposable loop disk.
# A mount that exists only in the unit's namespace must fail this image build.
test_device=/dev/disk/by-id/google-jarvis-notebooks
test_image=/var/tmp/jarvis-notebook-validation.img
test_unit=/run/systemd/system/jarvis-notebook-validation.service
test_loop=""
test_deployment=/run/jarvis-compose-validation
cleanup_notebook_validation() {
  systemctl stop jarvis-notebook-validation.service || true
  if mountpoint -q /mnt/jarvis-notebooks; then
    umount /mnt/jarvis-notebooks
  fi
  [[ -z "$test_loop" ]] || losetup --detach "$test_loop"
  rm -f "$test_device" "$test_image" "$test_unit" /run/jarvis-notebook-storage.json
  rm -rf "$test_deployment"
  systemctl daemon-reload
}
[[ ! -e "$test_device" ]]
trap cleanup_notebook_validation EXIT
truncate -s 64M "$test_image"
test_loop=$(losetup --find --show "$test_image")
install -d -m 0755 /dev/disk/by-id
ln -s "$test_loop" "$test_device"
sed '/^Requires=dev-disk-/d; /^After=local-fs-pre.target /d; /^Before=jarvis-compose@notebook.service/d' \
  /etc/systemd/system/jarvis-notebook-storage.service >"$test_unit"
systemctl daemon-reload
systemctl start jarvis-notebook-validation.service
mountpoint -q /mnt/jarvis-notebooks
/usr/local/sbin/jarvis-notebook-storage verify /mnt/jarvis-notebooks
systemd-run --quiet --wait --pipe --collect --unit=jarvis-notebook-verify-validation \
  --property=ProtectSystem=strict \
  --property=RuntimeDirectory=jarvis-notebook-verify-validation \
  --property=ReadWritePaths=/run/jarvis-notebook-verify-validation \
  /usr/local/sbin/jarvis-notebook-storage verify /mnt/jarvis-notebooks
# A new host has candidate assets but no active deployment directory.
install -d -m 0700 "$test_deployment/notebook/compose.candidate"
install -m 0644 /tmp/notebook.yml /tmp/notebook.systemd.yml /tmp/notebook.storage.yml \
  "$test_deployment/notebook/compose.candidate/"
cat >"$test_deployment/notebook/runtime.candidate.env" <<'EOF'
IMAGE=us-central1-docker.pkg.dev/jarvis-validation-stage/research/base
RP_ENV=stage
RP_CLOUD=gcp
RP_PROJECT_ID=jarvis-validation-stage
RP_STORAGE_URI=gs://jarvis-validation-stage-data
RP_SCRATCH_URI=gs://jarvis-validation-stage-scratch
NOTEBOOKS_HOST_PATH=/mnt/jarvis-notebooks
EOF
cat >"$test_deployment/notebook/.env.candidate-tag" <<'EOF'
IMAGE_TAG=validation
IMAGE_DIGEST=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
IMAGE_DIGEST_SUFFIX=@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
EOF
chmod 0600 "$test_deployment/notebook/runtime.candidate.env" "$test_deployment/notebook/.env.candidate-tag"
JARVIS_ROOT="$test_deployment" /usr/local/sbin/jarvis-compose candidate-config notebook
test ! -e "$test_deployment/notebook/compose"
cleanup_notebook_validation
trap - EXIT

dpkg-query -W containerd.io docker-buildx-plugin docker-ce docker-ce-cli docker-compose-plugin google-cloud-ops-agent rsync >/dev/null
test "$(dpkg-query -W -f='${Version}' containerd.io)" = "$CONTAINERD_VERSION"
test "$(dpkg-query -W -f='${Version}' docker-buildx-plugin)" = "$BUILDX_VERSION"
test "$(dpkg-query -W -f='${Version}' docker-ce)" = "$DOCKER_ENGINE_VERSION"
test "$(dpkg-query -W -f='${Version}' docker-ce-cli)" = "$DOCKER_CLI_VERSION"
test "$(dpkg-query -W -f='${Version}' docker-compose-plugin)" = "$COMPOSE_VERSION"
[[ "$(dpkg-query -W -f='${Version}' google-cloud-ops-agent)" == "$OPS_AGENT_VERSION"* ]]
test "$(dpkg-query -W -f='${Version}' rsync)" = "$RSYNC_VERSION"
docker --version
docker buildx version
docker compose version
systemctl is-enabled docker.service
systemctl is-active --quiet docker.service
python3 -m py_compile /usr/local/lib/jarvis/metrics.py /usr/local/sbin/jarvis-platform-metrics
python3 -m py_compile /usr/local/lib/jarvis/compose_selection.py
systemctl is-enabled jarvis-platform-metrics.timer
systemd-analyze verify /etc/systemd/system/jarvis-platform-metrics.service /etc/systemd/system/jarvis-platform-metrics.timer
grep -Fq "jarvis_container_metrics" /etc/google-cloud-ops-agent/config.yaml
systemctl is-enabled google-cloud-ops-agent.service
systemctl is-active --quiet google-cloud-ops-agent.service

test "$(sysctl -n kernel.kptr_restrict)" = "2"
test "$(sysctl -n kernel.dmesg_restrict)" = "1"
test "$(sysctl -n net.ipv4.conf.all.accept_redirects)" = "0"
sshd -t

apt_daily_state=$(systemctl is-enabled apt-daily.timer 2>/dev/null || true)
apt_upgrade_state=$(systemctl is-enabled apt-daily-upgrade.timer 2>/dev/null || true)
[[ "$apt_daily_state" =~ ^(disabled|masked)$ ]]
[[ "$apt_upgrade_state" =~ ^(disabled|masked)$ ]]
grep -Fq '"update_strategy": "replace-image"' /etc/jarvis-host-image.json
grep -Fq "\"git_revision\": \"${GIT_REVISION}\"" /etc/jarvis-host-image.json
grep -Fq "\"docker_repository_key_sha256\": \"${DOCKER_REPO_KEY_SHA256}\"" /etc/jarvis-host-image.json
grep -Fq "\"ops_agent_installer_sha256\": \"${OPS_AGENT_INSTALLER_SHA256}\"" /etc/jarvis-host-image.json
python3 - <<'PY'
import hashlib
import json
from pathlib import Path

manifest = json.loads(Path('/etc/jarvis-host-image.json').read_text())
assert manifest['supervisor_contract'] == {'compose_selection': 1, 'marimo': True}
for name, path in {
    'jarvis-compose': '/usr/local/sbin/jarvis-compose',
    'compose_selection.py': '/usr/local/lib/jarvis/compose_selection.py',
}.items():
    assert manifest['supervisor_files_sha256'][name] == hashlib.sha256(Path(path).read_bytes()).hexdigest()
PY

# A reusable machine image must not contain builder credentials or SSH keys.
test ! -e /root/.config/gcloud/application_default_credentials.json
test ! -e /home/packer/.config/gcloud/application_default_credentials.json
forbidden=$(find /root /home -xdev -type f \( -name '*.pem' -o -name '*.p12' \) -print -quit)
if [[ -n "$forbidden" ]]; then
  echo "credential or SSH material remains in the image" >&2
  exit 1
fi
