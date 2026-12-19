# TA Connect production operations and rollback

**2026 is live. Assume new submissions exist.** Do not run the migration scripts again. Never start 2024 over an active 2026 site, run `down -v`, prune volumes or reverse the semester migrations.

**Last verified deployment · December 18, 2026.** Version 2026.2.0 was running with Spring 2027 current. The nightly timer, six-month cleanup hook and failure handler were registered. Both mail tests reached the approved inbox after the SMTP credential change. See [release evidence](CHANGELOG.md) and [mail configuration and recovery](docs/EMAIL.md).

## Web-only release v2026.2.0

GitHub tag `v2026.2.0` identifies `91a7fb207117db62d005e681c97fbd87ac81eb68`. Publication does not confirm which version is running. For this upgrade the application schema, dependencies, deployment configuration and static assets are unchanged. Continue using the live project and database. The original 2024 rollback procedure is for the semester conversion only.

Use the deployment owner's tested upgrade helper. Before replacement it checks the old revision, tags the running image as `bc-tasystem-2026-live-web:v2026.1.0`, builds the new tag, checks the migration plan, current semester and role URL, and backs up the live database and media. This is an online server backup. Keep a separate protected copy. The helper waits for DEPLOY before switching. The normal Compose startup runs Django migrate, which should have no pending work. It then checks the running image, health, HTTPS, database and proxy container identities and Spring 2027. During replacement a failed check triggers an attempt to restore the prior web image. An interrupted session or Docker outage may require manual recovery.

After deployment, confirm Google login, role switching for an existing dual-role account, instructor scope, status filters and a schedule export containing full sections. Check the live revision with these commands on the Docker host.

```bash
cd "$HOME/bc-tasystem-2026" || exit 1
git rev-parse HEAD
sudo docker inspect -f '{{.State.Health.Status}} {{index .Config.Labels "org.opencontainers.image.revision"}}' bc-tasystem-2026-live-web-1
```

### Manual web rollback from 2026.2 to 2026.1 only

Use only for this release pair, after verifying no subsequent schema or configuration changes. Stop on any error. Preserve current production records and both images. Never start the old 2024 system for this procedure. Check for pending staff role changes because the earlier UI does not have a role switcher.

```bash
(
  set -eu
  cd "$HOME/bc-tasystem-2026"
  git diff --quiet HEAD --
  previous=bc-tasystem-2026-live-web:v2026.1.0
  revision=9b81845a3aa61730e9b518af80498d42a544820a
  test "$(sudo docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$previous")" = "$revision"
  git checkout --detach "$revision"
  sudo docker tag "$previous" bc-tasystem-2026-live-web:latest
  sudo docker compose -p bc-tasystem-2026-live -f docker-compose.prod.yml -f docker-compose.campus.yml up -d --no-build --no-deps --force-recreate web
)
```

Repeat the revision and health checks after startup. Verify HTTPS, login and the current semester. Retain the same database, media and certificates throughout.

## Which installation holds the data?

| Docker Compose project | Purpose at launch |
|---|---|
| `bc-tasystem-2026-live` | Production web, Caddy, PostgreSQL, media and static files. Use this project for backups. |
| `bc-tasystem-2026` | First migrated snapshot. Its proxy never opened. Its database is stale. |
| `bc-tasystem-2024` | Original database and uploads retained for recovery. Web and proxy stopped at cutover. |

The 2026 checkout and live project have different names. Plain `docker compose` can select the wrong installation. Treat the project name, image ID and mounted volumes as part of the release record.

## What changed

On December 17, 2026 Boston time (December 18 UTC), the semester release at commit `9b81845a3aa61730e9b518af80498d42a544820a` replaced the 2024 deployment. The old server checkout used a local merge at `5130a38` with local proxy and Compose changes. Preserve its containers, configuration and certificates. The new system uses Django 5.2, PostgreSQL 15 and Caddy with campus-managed TLS. See the [semester workflow](README.md) for import, closure and reopening.

The first migration passed but the operator prompt expired. The old site reopened. A subsequent preflight stopped on an incomplete TLS chain. The successful attempt added a separate public certificate bundle with the missing intermediates, verified HTTPS, stopped the old proxy and web, and took another backup. That **last** backup is the rollback baseline. The new project restored it into fresh volumes. The 2026 signing key changed, so users should expect to sign in again.

Five migrations ran — applications 0007, offers 0002 and courses 0003 through 0005. Courses now reference semesters. Applications and offers follow the course semester and have their own activity flags. The conversion retired the old text term column. Spring 2027 was explicitly made current. Semester reopening restores a closure snapshot within 2026. It does not roll back deployment.

Before launch the operator verified aggregate counts, uploaded-file references and 14 role pages with delivery suppressed. The web health check passed with SMTP configured, then Caddy opened. HTTPS returned 200 and the certificate chain verified. The initial health check covered the web service. Separate inbox tests subsequently confirmed delivery from Django and the backup alert service.

## Identify production and make a backup

On the Docker host, use Bash as the deployment owner. Run these definitions again in each new shell. Stop if the service names or mounts differ. The expected database and media volumes end in `-live_postgres_data` and `-live_media`.

```bash
cd "$HOME/bc-tasystem-2026" || exit 1
live() { sudo docker compose -p bc-tasystem-2026-live -f docker-compose.prod.yml -f docker-compose.campus.yml "$@"; }
live ps -a
sudo docker ps -a --filter name=bc-tasystem --format '{{.Names}} {{.Status}}'
sudo docker inspect --format '{{.Name}} {{.Image}} {{range .Mounts}}{{.Name}} {{end}}' bc-tasystem-2026-live-db-1 bc-tasystem-2026-live-web-1
```

**Always set TA_PROJECT.** The original helpers default to 2024. The following works with a running or stopped web container and a running database. Keep the printed directory. This command runs once. See the nightly backup section for the independent timer.

```bash
TA_PROJECT=bc-tasystem-2026-live bash scripts/backup.sh
```

Set FINAL to the exact absolute directory printed by that successful run. Verify the project and all files before continuing.

```bash
read -r -p 'Verified backup directory > ' FINAL
(cd "${FINAL:?}" && grep -Fx 'Project bc-tasystem-2026-live' manifest.txt &&
 sha256sum -c SHA256SUMS && gzip -t media.tar.gz &&
 tar -tzf media.tar.gz >/dev/null &&
 sudo docker exec -i bc-tasystem-2026-live-db-1 pg_restore --list < database.dump >/dev/null)
```

Stop on errors. Keep another verified copy in approved encrypted storage. Transfer the entire directory, including SHA256SUMS, and run `shasum -a 256 -c SHA256SUMS` inside the copy on macOS. A live backup may span concurrent writes. Use the freeze below for a consistent rollback point. Checksums alone do not establish restorability. Test a full restore in isolated storage with the matching release and outbound email disabled. The original rehearsal script expects the pre-migration schema and must not be used to validate a post-launch dump.

### Restore a backup to an isolated recovery environment

Use a separate, disposable Compose project on a recovery host with the correct release, an empty database and empty media volume, outbound email disabled and no proxy or public ports. Never use the live or retained projects for these commands. Define `recovery` as a shell function for that isolated Compose project only. Verify its resolved database and media mounts and the archive checksums first. Start only its database. The following example assumes the 2026 service layout and a media archive rooted at `./`. Check the archive layout before extraction.

```bash
recovery exec -T db sh -ec 'pg_restore -1 --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "${FINAL:?}/database.dump"
recovery run --rm --no-deps -T web sh -ec 'test -z "$(ls -A /app/src/media)" && tar --strip-components=1 --no-same-owner -xzf - -C /app/src/media' < "${FINAL:?}/media.tar.gz"
recovery run --rm --no-deps -T web python manage.py migrate --check
```

Stop after any error. Compare all five manifest counts, referenced files and current semester against the backup source. Check read-only views as each role. The historical 2024 release requires its own matching stack. Backups exclude signing keys, OAuth configuration, TLS keys and Docker images. Preserve them separately in approved storage.

## Incident decision

- For a wrong semester or accidental closure, use Manage Semesters. Inspect changes before reopening.
- For a web or TLS issue, preserve the current database and fix the service first. A site rollback is rarely necessary.
- For suspected corruption or a required return to 2024, obtain owner approval for downtime and follow the checkpoints below. Do not execute them as one unattended script.

### 1. Freeze and preserve 2026

Arrange an upstream maintenance restriction that allows only the operator. Pause jobs and other writers. Keep it in place through verification. Run the identification commands above first.

```bash
live stop -t 60 caddy web
live ps -a
```

Confirm both stopped and the live database is running. **Now repeat the backup and verification steps above.** Retain the post-launch database, media, configuration, image IDs and a second protected copy. If backup fails, stop here and recover access to the current data before attempting a switch.

### 2. Decide whether a return to 2024 is safe

Restore the final pre-cutover backup and the frozen live backup separately in isolated environments using matching code. Compare records by stable IDs, including edits, deletions, profiles, applications, answers, offers, decisions, TA assignments and uploaded-file hashes. Counts alone cannot detect edits. Account for notifications already sent. Keep student data out of tickets and logs.

**There is no automatic downgrade.** Have the owner approve a reconciliation record. Map semester references back to legacy term text and preserve 2026-only fields and closure history separately. Test any data transfer on a clone first. If changes cannot be represented safely, repair 2026 and resume it. Do not open the stale database. If legacy storage is damaged, restore the verified pre-cutover dump and media to fresh isolated storage with the matching old code and review the recovery plan before routing traffic.

### 3. Switch only after reconciliation and approval

The following assumes the retained 2024 containers and storage are intact and approved, 2026 web and Caddy are stopped, and public traffic is still restricted. Confirm the old database is running before starting web. Inspect the old proxy's certificate chain and uploaded-file access policy first. The 2026 chain fix and media restrictions do not automatically apply to 2024.

```bash
sudo docker inspect -f '{{.State.Running}}' bc-tasystem-2024-db-1
```

Proceed only on `true`. Start web, then wait for `healthy` before starting the proxy.

```bash
sudo docker start bc-tasystem-2024-web-1
sudo docker inspect -f '{{.State.Health.Status}}' bc-tasystem-2024-web-1
```

```bash
sudo docker start bc-tasystem-2024-caddy-1
```

Check HTTPS with a clean trust store, Google login, all roles, course visibility, decisions, assignments, authorized downloads and denied anonymous access. Compare against reconciled records. Require owner sign-off before removing the restriction. Record the active project and redirect backup jobs to it. Preserve both versions.

### 4. Resume 2026 if rollback is abandoned

Only if 2024 has accepted no unreconciled writes and the 2026 storage is intact. Stop any old proxy and web that were started. Keep the access restriction in place.

```bash
sudo docker stop bc-tasystem-2024-caddy-1 bc-tasystem-2024-web-1
live start web
live ps
```

Wait for healthy web, then run `live start caddy`. Repeat the checks above and verify the current semester. If either system accepted writes, reconcile them first. Do not run both web installations as writers.

## Renewal and follow-up

The 2026 proxy uses a separate full-chain file. When campus renews the certificate, rebuild that bundle with the new leaf and required intermediates, verify hostname, expiry and key pairing, validate Caddy, then reload or recreate the proxy under change control. A replacement of the old leaf alone will not update the live bundle. Verify HTTPS from a clean client. Keep the shared certificate directory available even after retiring the old installation.

## Nightly backups and post-launch rehearsal

The release tag `v2026.1.0` identifies the initial semester conversion. Use `v2026.2.0` for the later web release. The later main branch adds operating procedures and tools. Use a separate reviewed checkout for maintenance tools. Do not pull over the production checkout.

On a Linux Docker host using systemd, review `scripts/install-nightly.sh` and `scripts/backup.sh` before running `sudo bash scripts/install-nightly.sh` once. It refuses to replace existing files, runs a backup first, and enables the timer after verifying that backup. The service uses a root-owned script and the production project explicitly. It does not depend on an interactive sudo session. The timer runs daily at 02:15 server local time, with catch-up after downtime. A live backup does not freeze uploads or database writes. Use the incident freeze for a synchronized rollback point.

```bash
sudo systemctl list-timers --all bc-ta-2026-live-backup.timer
sudo systemctl show bc-ta-2026-live-backup.service -p Result -p ExecMainStatus
sudo journalctl -u bc-ta-2026-live-backup.service -n 25 --no-pager
sudo du -sh /var/backups/bc-ta-2026-live-backup
df -h /var
```

Check the last successful run and available disk space daily. If the service fails, inspect the journal and any partial directory, address the cause, then run `sudo systemctl start bc-ta-2026-live-backup.service` and check again. To pause future runs without removing archives use `sudo systemctl disable --now bc-ta-2026-live-backup.timer`. Resume with `sudo systemctl enable --now bc-ta-2026-live-backup.timer`. Changing the repository script does not update the installed copy.

### Six-month retention and failure notifications

After installing the timer, a separate one-time installer adds the policy. From a reviewed checkout, run `sudo bash scripts/install-policy.sh "$ALERT_ADDRESS"` with the approved recipient set locally. It previews the current archives, installs the service override and sends one test email. Do not rerun if files already exist. The address stays on the host. Verify inbox receipt separately.

Each successful backup service run triggers cleanup of completed production archives in `/var/backups/bc-ta-2026-live-backup`. Expiration is six calendar months after the UTC timestamp in the archive name, using the last day of the month if needed. Deletion happens on the first successful run at or after expiration. The newest backup is protected. The script checks the newest and all expired archives before deletion and refuses cleanup if validation fails. Partial directories, cutover archives, separate downloads and off-host copies require independent review. These archives contain student records. The service does not encrypt them or transfer them off-host.

The systemd failure handler runs independently of Docker as the deployment account. It uses the 2026 environment file and TLS-protected SMTP. Notifications include the service name and time, without logs, passwords or student data. A failed backup or failed cleanup triggers the same alert. A powered-off server, disabled timer, broken network or failed mail service can prevent notification. Keep an independent freshness check.

```bash
sudo /usr/bin/python3 -I /usr/local/sbin/bc-ta-backup-policy preview
sudo systemctl show bc-ta-2026-live-backup.service -p OnFailure -p ExecStartPost
sudo systemctl status bc-ta-2026-live-backup.timer --no-pager
sudo journalctl -u bc-ta-2026-live-backup-alert@failure.service -n 20 --no-pager
```

If the test fails, inspect the journal for `bc-ta-2026-live-backup-alert@test.service` and fix delivery before relying on alerts. Check the main backup journal for the underlying failure. Never paste credentials into a support request. To suspend deletion while keeping backups and alerts running, edit the retention drop-in under `/etc/systemd/system/bc-ta-2026-live-backup.service.d/` to remove the cleanup ExecStartPost line, then run `sudo systemctl daemon-reload` and verify the settings again.

### Verify a current backup on an authorized Mac

Run `bash scripts/fetch-live.sh` to take a separate current backup and download it, or use a verified copy from the timer. With the matching application code and Docker available, run the following from the checkout containing the recovery scripts. Substitute the actual expected current term when it changes.

```bash
docker build -f Dockerfile.prod -t ta-semester-preflight:local .
read -r -p 'Local live backup directory > ' BACKUP
bash scripts/rehearse-live.sh "${BACKUP:?}" "Spring 2027"
```

The rehearsal checks checksums, restores PostgreSQL and media in temporary containers with no external networking, checks five manifest counts, confirms the current semester and schema, checks file references and exercises 14 role pages. It suppresses delivery and uses test sessions. It does not contact Google or verify SMTP. A failure due to concurrent changes needs investigation and another backup. Do not apply migrations to make a mismatched rehearsal pass.
