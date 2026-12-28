#!/usr/bin/env bash
set -euo pipefail
[[ $(id -u) == 0 && -f /opt/jarvis-dash005/provider/world.json && -f /opt/jarvis-dash005/last-backup.json ]]
root=/opt/jarvis-dash005
cat > "$root/backup-failure.sh" <<'GUARD'
#!/usr/bin/env bash
set -euo pipefail
if [[ ${SERVICE_RESULT:-failure} != success ]]; then
 /bin/systemctl stop jarvis-dash005-backup.timer
 /bin/systemctl stop jarvis-dash005-hub.service
 /usr/bin/date -u +%FT%TZ > /opt/jarvis-dash005/backup-failed-at
fi
GUARD
chmod 700 "$root/backup-failure.sh"
cat > "$root/backup.service" <<'UNIT'
[Unit]
Description=Immutable DASH-005 registry and metadata backup
After=jarvis-dash005-hub.service
ConditionPathExists=/opt/jarvis-dash005/provider/world.json
[Service]
Type=oneshot
User=root
WorkingDirectory=/opt/jarvis-dash005/source
Environment=PYTHONPATH=/opt/jarvis-dash005/source:/opt/jarvis-dash005
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/opt/jarvis-dash005/source/.venv/bin/python /opt/jarvis-dash005/provider_backup.py snapshot
ExecStopPost=/opt/jarvis-dash005/backup-failure.sh
TimeoutStartSec=45
Restart=no
StandardOutput=append:/opt/jarvis-dash005/provider/backup.log
StandardError=inherit
UNIT
cat > "$root/backup.timer" <<'UNIT'
[Unit]
Description=Bounded DASH-005 backup cadence during approved VM windows
[Timer]
OnBootSec=30
OnUnitActiveSec=120
AccuracySec=1
Unit=jarvis-dash005-backup.service
[Install]
WantedBy=timers.target
UNIT
install -m 0644 "$root/backup.service" /etc/systemd/system/jarvis-dash005-backup.service
install -m 0644 "$root/backup.timer" /etc/systemd/system/jarvis-dash005-backup.timer
systemctl daemon-reload
systemctl enable --now jarvis-dash005-backup.timer
