#!/usr/bin/env bash
# Run with sudo from a reviewed checkout, with backup.sh in the same directory.
set -euo pipefail
umask 077
test "$(id -u)" = 0
command -v docker >/dev/null
test -d /run/systemd/system
name=bc-ta-2026-live-backup
unit=/etc/systemd/system/$name
dest=/usr/local/sbin/$name
base=/var/backups/$name
for file in "$dest" "$unit.service" "$unit.timer" "$base"; do
    if [[ -e "$file" || -L "$file" ]]; then echo "Already exists: $file. Inspect before changing."; exit 1; fi
done
docker inspect -f '{{.State.Running}}' bc-tasystem-2026-live-db-1 | grep -qx true
docker inspect -f '{{.State.Running}}' bc-tasystem-2026-live-web-1 | grep -qx true
test "$(df -Pk /var | awk 'END{print $4}')" -gt 5242880
install -d -m 700 "$base"
install -m 700 "$(dirname "$0")/backup.sh" "$dest"
cat > "$unit.service" <<EOF
[Unit]
Description=TA Connect live database and media backup
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
UMask=0077
Environment=TA_PROJECT=bc-tasystem-2026-live
Environment=TA_BACKUP_DIR=$base
ExecStart=$dest
TimeoutStartSec=1h
EOF
cat > "$unit.timer" <<EOF
[Unit]
Description=Nightly TA Connect production backup

[Timer]
OnCalendar=*-*-* 02:15:00
Persistent=true

[Install]
WantedBy=timers.target
EOF
chmod 644 "$unit.service" "$unit.timer"
systemctl daemon-reload
systemctl start "$name.service"
dirs=("$base"/bc-tasystem-2026-live-*)
test "${#dirs[@]}" = 1
(cd "${dirs[0]}"; sha256sum -c SHA256SUMS; grep -Fx 'Project bc-tasystem-2026-live' manifest.txt; grep -q 'TABLE DATA public courses_semester ' archive.list)
systemctl enable --now "$name.timer"
systemctl is-active "$name.timer"
systemctl list-timers --all "$name.timer" --no-pager
