#!/usr/bin/env bash
# Read-only Docker backup. Run as the backup owner, not as root.
set -euo pipefail
umask 077
project=${TA_PROJECT:-bc-tasystem-2024}
base=${TA_BACKUP_DIR:-"$HOME/ta-backups"}
db="$project-db-1"
web="$project-web-1"
engine=(docker)
if ! docker info >/dev/null 2>&1; then
    engine=(sudo docker)
fi
mkdir -p "$base"
work=$(mktemp -d "$base/.partial-XXXXXXXX")
trap 'echo "Backup incomplete. Check private directory $work" >&2' ERR
stamp=$(date -u +%Y%m%dT%H%M%SZ)
target="$base/$project-$stamp-${work##*.partial-}"
"${engine[@]}" exec "$db" sh -ec 'exec pg_dump --no-password -U "${POSTGRES_USER:?}" -d "${POSTGRES_DB:?}" -Fc' > "$work/database.dump"
"${engine[@]}" exec -i "$db" pg_restore --list < "$work/database.dump" > "$work/archive.list"
grep -q 'TABLE DATA public applications_application ' "$work/archive.list"
grep -q 'TABLE DATA public offers_offer ' "$work/archive.list"
# docker cp also works with the web container stopped during a write freeze.
"${engine[@]}" cp "$web:/app/src/media/." - | gzip -c > "$work/media.tar.gz"
gzip -t "$work/media.tar.gz"
tar -tzf "$work/media.tar.gz" >/dev/null
{
    printf 'Backup started UTC %s\nProject %s\n' "$stamp" "$project"
    "${engine[@]}" inspect --format '{{.Name}} {{.Image}} {{.State.Status}}' "$db" "$web"
    "${engine[@]}" exec -i "$db" sh -ec 'exec psql -X --no-password -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -At' <<'SQL'
SELECT current_database(),current_setting('server_version');
SELECT 'users',count(*) FROM users_customuser
UNION ALL SELECT 'courses',count(*) FROM courses_course
UNION ALL SELECT 'applications',count(*) FROM applications_application
UNION ALL SELECT 'offers',count(*) FROM offers_offer
UNION ALL SELECT 'assignments',count(*) FROM courses_course_current_tas;
SQL
} > "$work/manifest.txt"
(
    cd "$work"
    sha256sum database.dump media.tar.gz archive.list manifest.txt > SHA256SUMS
    sha256sum -c SHA256SUMS
)
mv "$work" "$target"
trap - ERR
printf 'Verified backup: %s\n' "$target"
