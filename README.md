# TA Connect · Boston College

TA Connect helps students apply for teaching assistant positions and helps professors review applications, make offers and evaluate TAs.

## Production and release records

The last verified production release is [v2026.2.0](https://github.com/mairasamary/bc-tasystem-2026/tree/v2026.2.0), deployed December 18, 2026. Spring 2027 was current at verification. The live Compose project is `bc-tasystem-2026-live`. Documentation commits on main can be newer than the running application.

| Task | Guide |
|---|---|
| Trace changes, migration results and tests | [Release and deployment history](CHANGELOG.md) |
| Manage terms and reopen a closure | [Administrator workflow](#administrator-workflow) |
| Understand course, application and offer relationships | [Domain model](#domain-model) |
| Back up, restore or roll back production | [Operations](OPERATIONS.md) |
| Configure notifications and test failure alerts | [Email operations](docs/EMAIL.md) |
| Set up a new server | [Deployment](DEPLOYMENT.md) |

## 2026 semester management

A student who applied or worked last semester should start the next hiring cycle with a fresh application allowance. The system now uses one explicitly selected semester for the dashboards, course catalog, applications, offers, schedule export and TA evaluations. Closing a semester preserves its decisions and TA assignments for historical review.

**After initial installation or the first conversion from legacy terms, a superuser must select the current semester.** Until then the regular lists are empty. Routine application updates preserve that selection. A date, a student's last assignment or the alphabetical order of term names never determines which semester opens.

## Administrator workflow

1. Sign in as a superuser and open **Manage semesters** at `/semesters/`. Review migrated terms before creating one. For a new term, enter a name such as **Fall 2026**. Dates are optional and informational.
2. Create courses using the semester dropdown or upload a workbook under **Courses → Upload Courses**. Check **View records** to review upcoming courses.
3. Choose **Activate** when ready. Only one semester can be current. Students and faculty see its name above the page content. Existing courses keep their semester when edited.
4. At the end of hiring and teaching, confirm **Close semester**. This archives the current courses, applications and offers in one transaction. It preserves decision statuses, evaluations and roster links. Future semesters remain available. The confirmation screen shows the active record counts and saves a restore point when you confirm. Assigned professors receive an evaluation request, including for full courses. The link allows evaluation of their own assignments in that closed semester.
5. Open **View records** for a read-only summary of courses, applications and offers. Activate the next semester separately. Old application detail, résumé and decision links are unavailable through the normal views.

### Edit a semester

Under **Manage semesters**, choose **Edit** beside a semester name. Update the name, optional dates or both and choose **Save changes**. This also works for archived semesters. The semester ID, status, restore point, course links, applications and offers are preserved. Names must be unique after trimming spaces and ignoring case. The end date cannot precede the start date.

### Reuse an Excel workbook

Keep the existing .xlsx layout and header row. Under **Destination semester**, choose one of two options.

- **Use the Term column in the spreadsheet** is the default. Rows with blank terms are skipped. An unknown or archived term rolls back the import. After renaming a semester, use its new name in the workbook or select it from the dropdown.
- **Select a current or available semester** to import every course into that one semester, even when the Term cells contain older names or are blank. This leaves the file and current semester unchanged. Archived destinations are unavailable. Imports into an upcoming semester open its read-only records page.

Repeated uploads skip existing active sections matching semester, course code, section and class type, ignoring case and extra spaces. The first matching row wins. Existing schedules, instructors and TA assignments stay unchanged. The import reports additions, duplicates and excluded lectures.

### Reopen an accidentally closed semester

1. As a superuser, go to **Manage semesters → Reopen** next to the archived term. Check the closure date and record counts.
2. Choose **Yes** to make it current. If another semester is current, it becomes available without being closed. Choose **No** to leave the reopened semester available and keep the current selection unchanged.
3. Select **Reopen semester**. Check course availability, assignments and application counts. Reopening sends no notifications. It cannot recall evaluation requests already sent at closure.

Each closure stores the IDs of active courses, applications and offers, plus the courses open to applications. Reopening restores those flags on the existing rows and consumes the restore point. A later closure captures a new one. Decisions, assignments and evaluations are preserved. If an expected record is missing, the entire restore rolls back.

**No restore point** means the semester was archived before this feature was installed. The old data cannot distinguish previously inactive courses from those deactivated by closure. Review an earlier backup before attempting any manual recovery.

## Domain model

```mermaid
classDiagram
    class Semester {
        UUID id
        string name
        date start_date
        date end_date
        bool is_current
        bool is_active
    }
    class Course {
        string course
        string section
        int num_tas
        bool status
        bool is_active
    }
    class Application {
        datetime created_at
        bool is_active
        ApplicationStatus status
        withdraw()
        confirm()
    }
    class Offer {
        datetime created_at
        bool is_active
        OfferStatus status
        accept()
        reject()
    }
    Semester "1" -- "0..1" SemesterClosure : restore point
    Semester "1" -- "0..*" Course : semester
    Course "1" -- "0..*" Application : course
    Application "1" -- "0..*" Offer : application
    Course "1" -- "0..*" Offer : course
    CustomUser "0..1" -- "0..*" Course : professor
    CustomUser "0..*" -- "0..*" Course : current_tas
    CustomUser "1" -- "0..*" Application : student
    CustomUser "1" -- "0..*" Offer : recipient
    CustomUser "1" -- "0..*" Offer : sender
    Course "1" -- "0..*" CourseQuestion : course
    CourseQuestion "1" -- "0..*" ApplicationAnswer : question
    Application "1" -- "0..*" ApplicationAnswer : application
    CustomUser "1" -- "0..*" Notification : user
    Course "1" -- "0..*" TAEvaluation : course
    CustomUser "1" -- "0..*" TAEvaluation : reviewer
    CustomUser "1" -- "0..*" TAEvaluation : ta
    CustomUser "1" -- "0..1" StudentProfile : user
    StudentProfile "0..*" -- "0..*" Skill : skills
    CustomUser "1" -- "0..*" PastCourse : academic history
```

| Field | Meaning |
| --- | --- |
| Semester.is_current | Selects the hiring cycle shown to users. The database allows at most one current semester. |
| Semester.is_active | Available for preparation or current use. An archived semester cannot be current. |
| Course.semester | Required foreign key. Deleting a referenced semester is protected. Course.term returns its display name. |
| Course.is_active | Includes this course in the semester's active records. |
| Course.status | Open for applications. A full course remains visible with status set to false. |
| Application.is_active, Offer.is_active | Controls visibility independently of the decision. Both expose semester through their course. |

Applications retain PENDING, ACCEPTED, REJECTED, CONFIRMED or WITHDRAWN. Offers retain PENDING, ACCEPTED or REJECTED. Rejected and withdrawn applications remain visible until archived and do not count toward the five-application limit. Each lecture counts separately. Non-lecture applications count once per course code. A student may accept one position per semester. Acceptance confirms the selected application, withdraws other pending or accepted applications and rejects competing pending offers in the current semester.

### Developer notes

Use the scoped querysets before applying role and ownership checks, including for direct URLs and POST requests.

```python
Course.objects.current()
Application.objects.current().filter(student=request.user)
Offer.objects.current().filter(recipient=request.user)
request.user.course_working_for.current()
```

An offer must also reference an active application for the same course to appear. Use `course__semester` in ORM filters. The Python properties `application.semester` and `offer.semester` avoid storing duplicate semester IDs. Unscoped managers include history, so reserve them for explicit administrative or migration work.

The semester controls and POST transaction wrapper live in `src/courses/semesters.py`. The main request handlers live in `src/main/views.py`. Semester writes lock semester rows in a consistent order on databases supporting row locks. SQLite does not provide PostgreSQL-style row locking. Notifications are queued for delivery after commit.

## Install locally

From the repository root, use a Python virtual environment and install the pinned dependencies.

```bash
python -m pip install -r requirements.txt
cd src
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Use the administrator workflow above to create and activate the first semester.

## Production deployment

**Live site: see [production operations and rollback](OPERATIONS.md).** Use project `bc-tasystem-2026-live` for current backups.

Use [deployment setup](DEPLOYMENT.md) for a new installation only.

## Upgrade an existing database

1. Back up the database and uploaded files. Rehearse the upgrade on a restored copy with writes paused. Check for blank course terms and resolve them before migration. Review spelling variants such as “FA26” and “Fall 2026” manually.
2. From `src/`, run `python manage.py showmigrations` and `python manage.py migrate --plan`. This branch builds on `dev`. Confirm the existing migrations include `applications/0006_applicationanswer`, `courses/0002_coursequestion` and `users/0009_add_bc_student_worker_to_studentprofile`. Do not combine with the earlier main-based semester branch.
3. Run `python manage.py migrate`. For installations already using semester management, `courses/0005_semester_closure` adds the restore point table for future closures. The initial semester migrations add the semester and activity fields, leave historical submission timestamps unknown, normalize term case and whitespace for matching, link each course to a semester and remove the old text field. Semesters with no active courses are archived. Applications and offers on inactive courses become inactive. Other semesters remain available until reviewed. The data conversion is irreversible through Django. Restore the backup and matching code for rollback.
4. Compare course, application, offer and assignment totals with the backup. Check **View records**, then activate only the intended semester. Verify the three dashboard roles before reopening access.

## Verification

Run from `src/` against a test environment.

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Before production use, review deployment settings, rotate exposed credentials, configure private media access and disable debug mode.

## License

No license specified.

## Release preparation

The [original migration rehearsal](RELEASE.md) applies only to pre-conversion data. For a live incident, start with [the rollback decision](OPERATIONS.md#incident-decision).

For scheduled backups and isolated recovery tests, see [nightly operations](OPERATIONS.md#nightly-backups-and-post-launch-rehearsal).

## 2026.2 release

See [deployment and rollback](OPERATIONS.md#web-only-release-v202620). This release changes how staff view and report on the current semester. It needs no new database migration.

- **Users** — An administrator can assign another authorized account **Admin + Instructor**. This grants administrator privileges. Never grant it to a regular instructor just to preview a page. Existing accounts with both flags already qualify. Users cannot change their own role.
- **Navigation** — Dual-role users start in Admin view. Select Instructor view to see your teaching dashboard, your applications and offers you sent. The choice is stored in the session. Help follows the selected view. Switching changes presentation and record selection. It does not revoke administrator authority or impersonate a student.
- **Applications and Offers** — Administrators and instructors can filter each list by status. “Offer sent” describes an application awaiting a response. “Accepted” on the offer denotes the student's acceptance.
- **Courses → Staffing** — Administrators can review sections, including those filled to capacity. Filter by vacancies, pending offers or full staffing. Sort by course, open slots or pending offers. Open slots subtract confirmed TAs and pending offers from the target, with a minimum of zero. The report combines confirmed applications and current assignments once per person per section.
- **Export Schedule** — Includes full sections even from the open-only view. Search, instructor, course type and level still apply. The workbook includes pending offer recipients, slots not yet offered and pending application counts. Inactive sections and other semesters stay excluded.
- **Manage semesters** — Newest first, using the start date when available and the semester name otherwise. Creating a later semester does not automatically activate it.

### Acceptance checks before deployment

Run the Django tests, then use the [isolated recovery procedure](OPERATIONS.md) with a matching candidate image and a verified live backup. Use synthetic records for interactive testing. Confirm both menu choices and the corresponding help, compare a full section with its spreadsheet row, and check that a student cannot switch roles or see staff filters. Confirm the current term remains active and historical records stay out of the operational lists. Deploy only during an approved change.
