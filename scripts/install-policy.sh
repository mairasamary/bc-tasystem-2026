#!/bin/bash
set -euo pipefail
umask 077
name=bc-ta-2026-live-backup
unit=/etc/systemd/system/$name
tool=/usr/local/sbin/bc-ta-backup-policy
test "$(id -u)" = 0
systemctl is-active "$name.timer"
test -f "$unit.service"
test -r /home/taapp/bc-tasystem-2026/.env
for path in "$tool" /etc/bc-ta-backup-recipient "$unit.service.d/retention.conf" "$unit-alert@.service"; do
  if [[ -e "$path" || -L "$path" ]]; then echo "Existing policy file: $path"; exit 1; fi
done
/usr/bin/python3 -I "$(dirname "$0")/backup_policy.py" preview
install -m 755 "$(dirname "$0")/backup_policy.py" "$tool"
printf '%s\n' "${1:?Pass one alert address}" > /etc/bc-ta-backup-recipient
chgrp "$(id -gn taapp)" /etc/bc-ta-backup-recipient
chmod 640 /etc/bc-ta-backup-recipient
mkdir -p "$unit.service.d"
cat > "$unit-alert@.service" <<EOF
[Unit]
Description=TA Connect backup notification (%i)
After=network-online.target

[Service]
Type=oneshot
User=taapp
Environment=HOME=/home/taapp
ExecStart=/usr/bin/python3 -I $tool %i
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
TimeoutStartSec=90
EOF
cat > "$unit.service.d/retention.conf" <<EOF
[Unit]
OnFailure=$name-alert@failure.service

[Service]
ExecStartPost=/usr/bin/python3 -I $tool cleanup
EOF
chmod 644 "$unit-alert@.service" "$unit.service.d/retention.conf"
systemctl daemon-reload
systemctl show "$name.service" -p OnFailure -p ExecStartPost
systemctl is-active "$name.timer"
systemctl start "$name-alert@test.service"
systemctl show "$name-alert@test.service" -p Result -p ExecMainStatus
echo 'Policy installed. Test email accepted by SMTP.'
