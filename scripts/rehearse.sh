#!/usr/bin/env bash
# Rehearse only against an ephemeral, isolated PostgreSQL instance.
set -euo pipefail
umask 077
dir=${1:?Pass a verified backup directory}
term=${2:?Pass the semester name}
stamp=${3:-}
image=${TA_IMAGE:-ta-semester-rehearsal:local}
here=$(cd "$(dirname "$0")" && pwd)
cd "$dir"
if [[ -n "$stamp" ]]; then
    shasum -a 256 -c "SHA256SUMS_$stamp.txt"
    dump="bc_tasystem_$stamp.dump"
    media="bc_media_$stamp.tar.gz"
else
    shasum -a 256 -c SHA256SUMS
    dump=database.dump
    media=media.tar.gz
fi
gzip -t "$media"
docker image inspect "$image" >/dev/null
export POSTGRES_PASSWORD=$(openssl rand -hex 32)
export SECRET_KEY=$(openssl rand -hex 40)
export DATABASE_PASSWORD="$POSTGRES_PASSWORD"
id=$(docker run --rm -d --network none -e POSTGRES_PASSWORD -e POSTGRES_DB=ta_rehearsal postgres:15.15-alpine)
trap 'docker stop "$id" >/dev/null' EXIT
docker exec "$id" sh -ec 'for i in $(seq 1 60); do pg_isready -q -h 127.0.0.1 -U postgres && exit 0; sleep 1; done; exit 1'
docker exec -i "$id" pg_restore -U postgres -d ta_rehearsal --no-owner --no-privileges -1 < "$dump"
# Run in the isolated DB container's network namespace. No external network.
docker run --rm -i --network "container:$id" -e DATABASE_PASSWORD -e SECRET_KEY \
    -e DATABASE_HOST=127.0.0.1 -e DATABASE_PORT=5432 -e DATABASE_NAME=ta_rehearsal \
    -e DATABASE_USERNAME=postgres -e DEBUG=false -e ENV=prod -e DISABLE_EMAIL=true \
    -e ALLOWED_HOSTS=testserver -e PUBLIC_SITE_URL=https://testserver \
    -e CSRF_TRUSTED_ORIGINS=https://testserver -e TEST_TERM="$term" \
    -v "$PWD/$media:/tmp/backup.tar.gz:ro" -v "$here/verify_restore.py:/tmp/verify_restore.py:ro" \
    "$image" python manage.py shell -c 'exec(open("/tmp/verify_restore.py").read())'
