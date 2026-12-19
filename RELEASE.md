# TA Connect · Historical 2024 to 2026 migration rehearsal

**Live site: see [production operations and rollback](OPERATIONS.md).** Use project `bc-tasystem-2026-live` for current backups.

See the [deployment history](CHANGELOG.md) for the actual outcome. The following is the historical pre-cutover rehearsal for 2024 data only. Keep this guide outside the public web root. Never paste passwords, OAuth credentials, archive contents or student records into chat or logs.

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

For post-launch recovery use [the live rollback procedure](OPERATIONS.md).
