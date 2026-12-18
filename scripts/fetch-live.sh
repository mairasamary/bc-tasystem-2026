#!/usr/bin/env bash
# Run locally on macOS. Credentials stay in the interactive SSH terminal.
set -euo pipefail
umask 077
host=${TA_SSH_HOST:-taapp@cscigpu03.bc.edu}
local_root="$HOME/TA-Backups"
mkdir -p "$local_root"
folder=$(mktemp -d "$local_root/postlaunch-XXXXXXXX")
tag=${folder##*/}
remote="ta-backups/$tag"
ssh -o StrictHostKeyChecking=yes "$host" "umask 077; mkdir -p ta-backups && mkdir '$remote'"
scp -o StrictHostKeyChecking=yes "$(dirname "$0")/backup.sh" "$host:$remote/backup.sh"
ssh -t -o StrictHostKeyChecking=yes "$host" "TA_PROJECT=bc-tasystem-2026-live TA_BACKUP_DIR=\$HOME/$remote bash '$remote/backup.sh'"
scp -o StrictHostKeyChecking=yes "$host:$remote/bc-tasystem-2026-live-*/*" "$folder/"
cd "$folder"
shasum -a 256 -c SHA256SUMS
printf 'Local backup verified in %s\n' "$folder"
