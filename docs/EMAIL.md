# Production email and backup alerts

[Release history](../CHANGELOG.md) · [Production operations](../OPERATIONS.md) · [Django settings](../src/bcta/settings.py) · [Alert sender](../scripts/backup_policy.py)

## How mail leaves the system

| Path | Configuration | What to verify |
|---|---|---|
| Django | The web container receives its environment when created. [Notification code](../src/main/utils.py) schedules mail after database commit. | A successful application action alone does not establish delivery. Check the recipient inbox. |
| Backup and cleanup | The systemd failure handler reads the deployment account's environment file on each invocation. It uses Python SMTP independently of Docker. | The test service uses the configured alert recipient. Check both the service result and inbox. |

Both paths use the same authenticated mailbox and authorized institutional sender. The group alias is the visible From address. The mailbox authenticates to SMTP. Website users sign in using separate OAuth settings. Changing an SMTP password does not require changing the OAuth client or Django signing key.

## Configuration and ownership

Keep the deployment owner's environment file private with mode 0600. Never put a real credential in Git, a command argument, a screenshot or a support ticket. The alert reader expects one setting per line with no spaces around the equals sign. Use simple single-quoted values. Enter account details only in the protected server environment.

| Setting | Purpose |
|---|---|
| `EMAIL_HOST`, `EMAIL_PORT` | Gmail SMTP on port 587 |
| `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | Enable STARTTLS and disable implicit SSL for this port |
| `EMAIL_HOST_USER` | Full address of the authorized mailbox |
| `EMAIL_HOST_PASSWORD` | App password supplied privately by the mailbox owner |
| `DEFAULT_FROM_EMAIL` | Display name and verified institutional alias |
| `DISABLE_EMAIL` | Set to false for live Django delivery and true for rehearsals |

The live configuration uses STARTTLS with certificate verification. The mailbox owner verified the institutional alias and generated an app password. See Google's [sender alias instructions](https://support.google.com/mail/answer/22370?hl=en) and [app password instructions](https://support.google.com/mail/answer/185833). Coordinate credential changes with the account owner and institutional IT. The alert destination is managed separately in `/etc/bc-ta-backup-recipient`. Django's DISABLE_EMAIL flag does not disable the independent systemd service.

## Rotate or recover the configuration

1. Confirm the approved sender and test destination. Check the running revision, checkout and live project using the [operations guide](../OPERATIONS.md). Keep a protected rollback copy outside the checkout. Database and media backups exclude these secrets.
2. Confirm the replacement credential and alias with a controlled test. Use a private credential prompt. Preserve unrelated settings. Never paste Docker inspection output, rendered Compose configuration or SMTP debug logs into tickets.
3. During an approved brief interruption, run the following on the Docker host. Stop if the checkout differs from the deployed version. The commands compare the image IDs, check for pending migrations and recreate only web.

```bash
cd "$HOME/bc-tasystem-2026" || exit 1
live() { sudo docker compose -p bc-tasystem-2026-live -f docker-compose.prod.yml -f docker-compose.campus.yml "$@"; }
(
  set -eu
  test "$(stat -c %a .env)" = 600
  current=$(sudo docker inspect -f '{{.Image}}' bc-tasystem-2026-live-web-1)
  local_image=$(sudo docker image inspect -f '{{.Id}}' bc-tasystem-2026-live-web:latest)
  test "$current" = "$local_image"
  live config -q
  live exec -T web python manage.py migrate --check
  live up -d --no-deps --no-build --force-recreate web
  live ps
)
```

4. Wait for web health, verify HTTPS and confirm the database and proxy container IDs are unchanged. A simple restart retains the old environment. If startup fails, restore the protected configuration, repeat the web recreation and verify health. Avoid overwriting later configuration changes. A previous credential may already be invalid.
5. Run both authorized tests below. If only the alert fails, preserve the working mail settings and inspect the service account's access to the environment and recipient files. Revoke obsolete credentials once the new setup is confirmed.

## Controlled delivery tests

These commands send real messages. Use an approved inbox only. Run from the same shell with the live function defined above. Confirm the configured alert recipient privately before running the second command. Neither test requires student data or a deliberately failed backup.

```bash
read -r -p 'Approved test mailbox > ' recipient
live exec -T -e "TEST_RECIPIENT=${recipient:?}" web python manage.py shell <<'PY'
import os
from django.conf import settings
from django.core.mail import send_mail
from django.core.validators import validate_email

recipient = os.environ['TEST_RECIPIENT']
validate_email(recipient)
if settings.EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend':
    raise RuntimeError('SMTP delivery is disabled')
sent = send_mail('TA Connect production email test',
                 'Django production mail verification. No action needed.',
                 settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False)
if sent != 1:
    raise RuntimeError('Check SMTP delivery')
print('SMTP accepted the Django test')
PY
```

```bash
sudo systemctl start bc-ta-2026-live-backup-alert@test.service
sudo systemctl show bc-ta-2026-live-backup-alert@test.service --no-pager -p Result -p ExecMainStatus
```

Confirm **TA Connect production email test** and **TA Connect backup alert test** in the destination inbox. Verify the actual From address and display name. During the December 18 rollout, both messages arrived using the authorized alias.

## Troubleshooting

| Symptom | Next check |
|---|---|
| Login fails with 535 | Verify the mailbox account, provider policy and app password. A sender alias cannot supply its own login credentials. |
| SMTPServerDisconnected during login | Check the first authentication error. During rollout a later disconnect obscured an earlier 535 response. Successful TLS alone does not verify login. |
| A dollar sign appears doubled in Compose output | Verify effective values privately inside the container. Report equality only. Avoid editing a credential based on rendered output alone. |
| Django works but alerts fail | Check the service journal below, file permissions and recipient configuration. |
| Both tests fail | Check shared account access, SMTP connectivity, TLS and recent credential changes. Verify backups directly while mail is unavailable. |
| Service reports success but inbox is empty | Check sender identity, spam, routing and quarantine. SMTP acceptance alone does not guarantee inbox delivery. |

```bash
sudo journalctl -u bc-ta-2026-live-backup-alert@test.service -n 20 --no-pager -o cat
sudo systemctl show bc-ta-2026-live-backup.service --no-pager -p Result -p OnFailure -p ExecStartPost
sudo systemctl list-timers --all bc-ta-2026-live-backup.timer --no-pager
```

The test instance exercises the notification path. Check the backup journal and retention preview separately to confirm scheduling and cleanup.
