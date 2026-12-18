# TA Connect · Semester release and rollback

**Preparation only. No go-live has been authorized.** Sections 1–3 are non-disruptive. Section 4 and later require an approved window and a named operator. Keep this guide outside the public web root. Never paste passwords, OAuth credentials, archive contents or student records into chat or logs.

## 1. Release gates

- Pin the reviewed commit. The 2024 server checkout had a local merge on dev and local changes to its Caddy and Compose files. Preserve the checkout, existing containers, volumes, images, certificate files, environment and original routing. Do not pull over it. Compare the running image against the intended baseline before cutover.
- Arrange a separate 2026 checkout and Compose project. Check `docker compose ls`, `docker volume ls` and `docker ps`. The new project must have its own empty PostgreSQL, media and static volumes. Never point the new application at the old database. This conversion removes the legacy text term column.
- Have BC IT review the previously tracked SQLite artifact and any exposed credentials. Removing the file from this branch does not remove history. Rotate exposed keys, review previously imported instructor accounts, and reset or disable any shared login credentials before rollout. The new importer only fixes future accounts.
- Provision a private, mode 600 environment file using the configuration checklist in DEPLOYMENT.md. Use a fresh random signing key, separate database credentials, the approved HTTPS hostname, explicit allowed hosts and trusted origins. Set DATABASE_HOST=db, DATABASE_PORT=5432 and DISABLE_EMAIL=true for validation. No wildcards. Never commit this file.
- Reconcile local TLS changes with the new Caddy configuration. Preserve the campus certificate chain and renewal procedure. Deny /media/* at the proxy and test authenticated document routes. Verify secure cookies and HTTPS redirects. Review HSTS with the site owner after confirming HTTPS works for the entire site. The rehearsal does not enable HSTS.
- Test Google login, callback, POST logout and a controlled notification to an approved test mailbox on a private staging hostname before approving cutover. The automated rehearsal deliberately bypasses external identity providers and suppresses delivery. Check Google callback registration for the staging and live origins. Confirm whether institutional account restrictions are required.
- Agree on the target semester and maintenance window, pause scheduled writers, arrange a maintenance page or upstream access restriction, and designate who authorizes reopening. Keep sufficient disk space for both installations plus two backups.

### Campus TLS and access checks

Before changing existing file permissions, confirm the environment file owner, directory traversal rights, ACLs and which service identities need to read it. Have the owner restrict access and assess any prior exposure. Do not print environment values or run plain `docker compose config` in shared terminals. Use `config -q`.

For campus-managed certificates the commands in section 4 include `docker-compose.campus.yml`. In the new private environment set TLS_CERT_DIR to the approved absolute directory on the server and TLS_CHAIN_FILE and TLS_KEY_FILE to filenames within it. The directory must contain only the relevant certificate material and be readable by the proxy. Confirm how renewal and proxy reload will work. Keep private keys outside the checkout. The override uses a read-only mount. For automatic TLS only, omit the campus override and configure LETSENCRYPT_EMAIL.

Validate with the real chain before switching traffic. Verify a synthetic upload is inaccessible through the public media path and accessible only through the authorized application view. Do not probe student files. Confirm the configured public origin and registered callback ending in /oauth/google/callback. Exercise disabled and active test users and check that a synthetic notification reaches only the approved mailbox. Leave delivery disabled until authorized.

## 2. Back up without stopping the live site

Run as the server backup owner with Docker permission or interactive sudo. Use the 2026 scripts even while the old project is running.

```bash
bash scripts/backup.sh
```

The default container names are bc-tasystem-2024-db-1 and bc-tasystem-2024-web-1. Set TA_PROJECT to the actual Compose project name when it changes. TA_BACKUP_DIR defaults to ~/ta-backups. Each private timestamped directory contains database.dump, media.tar.gz, archive.list, manifest.txt and SHA256SUMS. The manifest contains aggregate counts and image IDs. Only use completed directories. A live dump is consistent within PostgreSQL, but the separate file capture and counts can differ during concurrent writes.

On a FileVault-enabled Mac authorized for this data, run the following from the 2026 checkout for an on-demand server backup and verified download. It requires a trusted SSH host key and prompts in Terminal. The helper writes only to the backup directory on the server.

```bash
bash scripts/fetch-rehearsal.sh
```

Keep at least one independently protected, institution-approved recovery copy. The archives are not encrypted by the scripts. Follow institutional retention and access policies. For unattended backups, run backup.sh with an authorized service identity from the server scheduler, monitor exit status, transfer to approved encrypted storage, and rehearse restores regularly. No schedule is installed here.

## 3. Rehearse locally

Run from the 2026 root. Set BACKUP to the completed local directory. No production environment file is needed. The script expects the new backup layout, with media paths relative to the media root.

```bash
docker build -f Dockerfile.prod -t ta-semester-rehearsal:local .
bash scripts/rehearse.sh "${BACKUP:?set BACKUP first}" "Spring 2027"
```

This restores to a disposable PostgreSQL 15.15 instance with networking disabled. It checks the migration plan, static collection, counts, file references and role-based requests. Activation is transactionally rolled back. Stop on any error. Review all deployment warnings. Confirm target counts against the latest source data, since semester activity can change.

## 4. Prepare a parallel installation during an approved change

Do not run this section on the old checkout. Use Bash on the server. Confirm the real container names and new project volumes first. The paths below assume the verified 2024 Compose names and a separate ~/bc-tasystem-2026 checkout.

```bash
set -euo pipefail
cd ~/bc-tasystem-2026
candidate() { docker compose -p bc-tasystem-2026 -f docker-compose.prod.yml -f docker-compose.campus.yml "$@"; }
candidate config -q
candidate build web
candidate up -d db
candidate exec -T db sh -ec 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Wait for readiness before continuing. Do not start the new web or proxy yet. The default web command automatically migrates on startup.

### Final write freeze and restore

Restrict incoming traffic first. Stop old web and proxy containers only after approval. Leave the old database running and untouched. Record exact image IDs and the old release. Confirm there are no other writers.

```bash
docker stop bc-tasystem-2024-caddy-1 bc-tasystem-2024-web-1
bash scripts/backup.sh
```

Set FINAL to the newly printed **server** directory, not the live rehearsal backup. The backup script can copy media from the stopped web container. Verify the final archive and secure a second copy before proceeding.

```bash
(cd "${FINAL:?set FINAL first}" && sha256sum -c SHA256SUMS)
candidate exec -T db sh -ec 'psql -XAt -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname = \$\$public\$\$"'
```

Proceed only if the table count is zero and the target media volume is empty. These commands use only the new Compose project. The media restore runs as the Django user. Confirm the new media archive contains one leading ./ component on every file and no unsafe paths. The command strips that component to preserve the mount permissions. Stop if the layout differs.

```bash
candidate exec -T db sh -ec 'pg_restore -1 --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$FINAL/database.dump"
candidate run --rm --no-deps -T web sh -ec 'test -z "$(ls -A /app/src/media)" && tar --strip-components=1 --no-same-owner -xzf - -C /app/src/media' < "$FINAL/media.tar.gz"
candidate run --rm --no-deps web python manage.py migrate --plan
```

Expect applications 0007, offers 0002, courses 0003, 0004 and 0005 on the original dev baseline. Stop on unexpected history or any failure. Never fake migrations or drop the old database. After reviewing the plan, run the following.

```bash
candidate run --rm --no-deps web python manage.py migrate --noinput
candidate run --rm --no-deps web python manage.py check --deploy
candidate up -d web
candidate run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile
candidate up -d caddy
candidate ps
```

Keep public access restricted during verification. Confirm server-specific TLS and DNS, admin sign-in and the intended current semester. In Manage semesters, inspect migrated records and explicitly activate the agreed term. Compare user, course, application, offer and assignment counts with the final manifest. Verify inactive sections are hidden, past records remain visible to admins, and direct public media access fails. Test authenticated files, application and offer lists, and all roles. Do not close a real semester as a test.

When the owner approves reopening, enable normal email delivery in the new environment and recreate only the new web service with `candidate up -d --force-recreate web`. Verify the health check and approved notification flow. Remove the access restriction and monitor errors, login and new submissions. Never run the two web installations as simultaneous writers.

## 5. Rollback

**Before reopening to users**, keep the maintenance restriction in place. Stop only the new containers that were started. If failure occurred before proxy startup, omit any services that do not exist.

```bash
candidate stop caddy web
docker start bc-tasystem-2024-web-1
docker start bc-tasystem-2024-caddy-1
docker ps --filter name=bc-tasystem-2024
```

Verify the old database, original counts, HTTPS, sign-in, media and dashboards before removing maintenance mode. Preserve the failed candidate for diagnosis. Do not use down -v or reverse the term conversion. If old storage has failed, restore the final dump and media to fresh isolated storage with the old application version and its original schema.

**After accepting any new writes**, first freeze traffic again, capture a new backup with TA_PROJECT=bc-tasystem-2026 and preserve both systems. Reconcile new applications, files, decisions and assignments with the owner before reverting or repairing forward. Simply switching to the old database would lose new submissions.
