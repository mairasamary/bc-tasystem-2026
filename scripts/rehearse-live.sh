#!/usr/bin/env bash
# Rehearse only against an ephemeral, isolated PostgreSQL instance.
set -euo pipefail
umask 077
dir=${1:?Pass a verified backup directory}
term=${2:?Pass the semester name}
image=${TA_IMAGE:-ta-semester-preflight:local}
here=$(cd "$(dirname "$0")" && pwd)
cd "$dir"
shasum -a 256 -c SHA256SUMS
grep -Fx 'Project bc-tasystem-2026-live' manifest.txt
grep -q 'TABLE DATA public courses_semester ' archive.list
expected=$(awk -F'|' '/^(users|courses|applications|offers|assignments)\|/{print $2}' manifest.txt | paste -sd, -)
dump=database.dump
media=media.tar.gz
gzip -t "$media"
docker image inspect "$image" >/dev/null
export POSTGRES_PASSWORD=$(openssl rand -hex 32)
export SECRET_KEY=$(openssl rand -hex 40)
export DATABASE_PASSWORD="$POSTGRES_PASSWORD"
id=$(docker run --rm -d --network none -e POSTGRES_PASSWORD -e POSTGRES_DB=bc_tasystem_2026 postgres:15.15-alpine)
trap 'docker stop -t 5 "$id" >/dev/null >/dev/null' EXIT
docker exec "$id" sh -ec 'for i in $(seq 1 60); do pg_isready -q -h 127.0.0.1 -U postgres && exit 0; sleep 1; done; exit 1'
docker exec -i "$id" pg_restore -U postgres -d bc_tasystem_2026 --no-owner --no-privileges -1 < "$dump"
# Run in the isolated DB container's network namespace. No external network.
docker run --rm -i -e EXPECTED="$expected" --network "container:$id" -e DATABASE_PASSWORD -e SECRET_KEY \
    -e DATABASE_HOST=127.0.0.1 -e DATABASE_PORT=5432 -e DATABASE_NAME=bc_tasystem_2026 \
    -e DATABASE_USERNAME=postgres -e DEBUG=false -e ENV=prod -e DISABLE_EMAIL=true \
    -e ALLOWED_HOSTS=testserver -e PUBLIC_SITE_URL=https://testserver \
    -e CSRF_TRUSTED_ORIGINS=https://testserver -e TEST_TERM="$term" \
    -v "$PWD/$media:/tmp/backup.tar.gz:ro" -v "$here/verify_live.py:/tmp/verify_live.py:ro" \
    "$image" sh -ec 'tar --strip-components=1 --no-same-owner -xzf /tmp/backup.tar.gz -C /app/src/media && python manage.py shell < /tmp/verify_live.py'
