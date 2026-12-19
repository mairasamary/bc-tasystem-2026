# TA Connect release and deployment history

Dates use Boston local time. This is a record of completed work. For live commands use [Operations](OPERATIONS.md). For day-to-day administration use the [semester guide](README.md#administrator-workflow).

## 2026-12-18 · Production mail and backup alerts

The first alert test failed during SMTP authentication. The network path, port 587 and STARTTLS worked. A diagnostic captured Google's first 535 rejection before a later disconnect obscured it. The application and backup service shared the rejected login.

An authorized BC mailbox successfully sent a one-time test with the institutional alias. The operator preserved the old configuration privately, changed the mail settings and recreated only the web container. HTTPS returned 200. The database and proxy remained in place. Both **TA Connect production email test** and **TA Connect backup alert test** arrived in the BC inbox from **BC TA Connect** using the institutional address.

This was a configuration change after deployment. It required no new application tag. The test exercised both senders without triggering a real backup failure or sending a student notification. See [Email operations](docs/EMAIL.md).

## 2026-12-18 · v2026.2.0

[Deployed source](https://github.com/mairasamary/bc-tasystem-2026/tree/v2026.2.0) · [Changes since 2026.1](https://github.com/mairasamary/bc-tasystem-2026/compare/v2026.1.0...v2026.2.0) · [Web rollback](OPERATIONS.md#manual-web-rollback-from-20262-to-20261-only)

Commit `91a7fb2` incorporated the work from `fall_2026_improvements` into the semester-aware application. The original changes covered [staffing and exports](https://github.com/mairasamary/bc-tasystem-2026/commit/eb0f6e2), [status filters](https://github.com/mairasamary/bc-tasystem-2026/commit/e16a5b9) and [role switching](https://github.com/mairasamary/bc-tasystem-2026/commit/b39b10a).

- Users with both administrator and instructor flags can change their view for the session. Dashboard, lists and help follow the selection. Real permissions remain in effect. A different administrator can assign the combined role. The local sample-account chooser is excluded from production.
- Staff can filter applications and offers by status. An application showing **Offer sent** is awaiting a response. The offer itself shows **Accepted** once accepted.
- The administrator Staffing view shows section counts and vacancies. Confirmed applicants and roster members count once per section. Pending offers reserve slots. Schedule exports include filled sections and report pending offer recipients, open slots and pending applications.
- Semester lists use start dates or inferred chronological order. Explicit activation still controls which data is current. Inactive and historical sections remain excluded from operational reports.

All 48 Django tests passed. Django detected no model changes. The candidate passed 14 role-page checks on an isolated copy of the post-launch backup. Interactive testing used sample accounts and disabled mail.

The initial update stopped before web replacement because server Git 2.17.1 lacked `git switch`. The corrected procedure used `git checkout --detach` and verified a fresh backup. Only the web container was replaced. The running revision, web health, HTTPS 200, Spring 2027 and unchanged PostgreSQL and Caddy container IDs were checked. The operator confirmed the site worked. No schema migration or semester reactivation was needed.

## 2026-12-18 · Backup automation and recovery

The live project is **`bc-tasystem-2026-live`**. The [nightly service](scripts/install-nightly.sh) runs at 02:15 server local time. Its first manual run and the December 18 scheduled run succeeded. The operator downloaded the initial post-launch snapshot and verified its checksums. The [isolated restore](scripts/rehearse-live.sh) passed with the expected schema, semester, record counts, upload references and role pages.

The [retention policy](scripts/backup_policy.py) was installed with a systemd post-success cleanup and a failure handler. The preview verified the newest backup and found zero expired archives. Local tests exercised six-month expiry, corruption protection and simulated notifications. No production deletion was observed during installation. The timer does not automatically export copies to another host. See [retention and alerts](OPERATIONS.md#six-month-retention-and-failure-notifications).

## 2026-12-17 · v2026.1.0

[Deployed source](https://github.com/mairasamary/bc-tasystem-2026/tree/v2026.1.0) · [Domain model](README.md#domain-model) · [Historical rehearsal](RELEASE.md)

The independent 2026 repository retained the nine original branches. Historical Google credentials were redacted during the copy. The migration was based on the deployed 2024 dev source and its actual migration history. The old checkout and its local deployment configuration were preserved.

- Introduced one explicitly current semester. Courses reference a semester. Applications and offers derive it through their course and carry independent activity flags. The five-application allowance follows the current semester.
- Added semester creation, editing, activation, historical review, closure and reopening from a saved closure snapshot. Added spreadsheet destination selection and duplicate detection for repeated imports.
- Upgraded to Python 3.11 and Django 5.2. Added OAuth state and verified-email checks, disabled-account enforcement, POST logout, unusable initial passwords for newly imported instructors, secure production settings and a proxy block on direct media URLs.
- Rehearsed an isolated restore, migration and recovery using the original code. The first live attempt timed out before accepting traffic and 2024 reopened. A subsequent preflight found an incomplete certificate chain. A separate full-chain bundle passed verification. The successful retry took another frozen backup and used fresh storage under the live project. The abandoned project without the `-live` suffix remains a stale snapshot.

### Conversion order and evidence

Django resolved the dependencies for these migrations. Never replay the conversion manually against the live system.

| Migration | Purpose |
|---|---|
| [applications 0007](src/applications/migrations/0007_semester_fields.py) | Introduce application activity and submission metadata |
| [offers 0002](src/offers/migrations/0002_semester_fields.py) | Introduce offer activity |
| [courses 0003](src/courses/migrations/0003_semester_fields.py) | Introduce semesters and the course relationship |
| [courses 0004](src/courses/migrations/0004_assign_semesters.py) | Convert text terms, archive inactive history and remove the old term column |
| [courses 0005](src/courses/migrations/0005_semester_closure.py) | Store closure snapshots for future reopening |

The successful freeze backup began December 18 at 04:17 UTC, still December 17 in Boston. The following counts matched before and after conversion and in the first restored live backup. These are historical checks, never fixed expectations for future restores.

| Record | Preserved total | Current at launch |
|---|---:|---:|
| Users | 123 | — |
| Courses | 130 | 38 |
| Applications | 161 | 1 |
| Offers | 47 | 0 |
| TA assignments | 39 | — |

Spring 2027 was explicitly activated. All 271 distinct referenced upload paths were accounted for among 283 files. Six administrator, four instructor and four student page checks passed. These used test sessions with external delivery disabled.

## Follow-up

Retain independent encrypted recovery copies and monitor backup freshness. Review the legacy account and credential risks with institutional IT. Confirm certificate renewal responsibility and assess HSTS separately. The current mail credential depends on an individual institutional account. Plan a managed sender or relay and keep a separate way to detect mail outages. Keep private archives, recipient details, credentials, server-specific recovery paths and student records outside this repository.
