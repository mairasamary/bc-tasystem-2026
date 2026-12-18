"""Run through rehearse.sh only. Print counts, never individual records."""
import os
import tarfile
from django.conf import settings
from django.core.management import call_command
from django.db import connection, transaction
from django.test import Client
from django.urls import reverse
from applications.models import Application
from courses.models import Course, Semester
from offers.models import Offer
from users.models import CustomUser, StudentProfile

if (connection.settings_dict['NAME'] != 'ta_rehearsal'
        or connection.settings_dict['HOST'] != '127.0.0.1'
        or settings.EMAIL_BACKEND != 'django.core.mail.backends.dummy.EmailBackend'):
    raise RuntimeError('Use the isolated rehearsal container only.')


def counts():
    with connection.cursor() as cursor:
        cursor.execute("""SELECT (SELECT count(*) FROM users_customuser),
            (SELECT count(*) FROM courses_course), (SELECT count(*) FROM applications_application),
            (SELECT count(*) FROM offers_offer), (SELECT count(*) FROM courses_course_current_tas)""")
        return cursor.fetchone()


before = counts()
print('Before (users, courses, applications, offers, assignments)', before)
call_command('check', deploy=True)
call_command('migrate', plan=True)
call_command('migrate', interactive=False)
call_command('collectstatic', interactive=False, verbosity=0)
if counts() != before:
    raise RuntimeError('Record counts changed unexpectedly')
print('After', counts())
with tarfile.open('/tmp/backup.tar.gz', 'r:gz') as archive:
    paths = {m.name.removeprefix('./') for m in archive if m.isfile()}
refs = set()
for model, fields in [(Application, ['resume', 'profile_photo']),
                      (StudentProfile, ['resume', 'profile_photo', 'cv'])]:
    for row in model.objects.values_list(*fields):
        refs.update(v for v in row if v)
missing = {v for v in refs if v not in paths and 'media/' + v not in paths}
print('Media files, references, missing', len(paths), len(refs), len(missing))
with transaction.atomic():
    target = Semester.objects.get(name=os.environ['TEST_TERM'], is_active=True)
    Semester.objects.filter(is_current=True).update(is_current=False)
    target.is_current = True
    target.save(update_fields=['is_current'])
    print('Current courses, applications, offers',
          [model.objects.current().count() for model in (Course, Application, Offer)])
    for role, users in [
        ('admin', CustomUser.objects.filter(is_superuser=True)),
        ('professor', CustomUser.objects.filter(professor=True, is_superuser=False)),
        ('student', CustomUser.objects.filter(professor=False, is_superuser=False,
                                             profile_welcome_acknowledged=True)),
    ]:
        user = next((u for u in users.filter(is_active=True)
                     if role != 'student' or u.has_complete_profile_for_apply()), None)
        if user is None:
            raise RuntimeError('No testable account for ' + role)
        client = Client()
        client.force_login(user, backend='django.contrib.auth.backends.ModelBackend')
        pages = ['dashboard', 'applications', 'offers', 'courses']
        if role == 'admin':
            pages += ['semesters', 'upload_courses']
        for page in pages:
            status = client.get(reverse(page), secure=True).status_code
            if status != 200:
                raise RuntimeError(f'{role} {page} returned {status}')
        print(role, len(pages), 'pages OK')
    transaction.set_rollback(True)
if missing:
    raise RuntimeError('Review missing media before release')
