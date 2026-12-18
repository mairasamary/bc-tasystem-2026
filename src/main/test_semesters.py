from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from applications.models import Application, ApplicationStatus
from courses.models import Course, Semester
from offers.models import Offer, OfferStatus
from users.models import CustomUser, StudentProfile


class SemesterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = CustomUser.objects.create_user('student@example.org', profile_welcome_acknowledged=True,
                                                   eagleid=12345678)
        StudentProfile.objects.create(user=cls.student, resume='sample.pdf', graduation_year=2028)
        cls.prof = CustomUser.objects.create_user('faculty@example.org', professor=True)
        cls.admin = CustomUser.objects.create_superuser('admin@example.org')
        cls.now = Semester.objects.create(name='Fall 2026', is_current=True)
        cls.next = Semester.objects.create(name='Spring 2027')
        cls.old = Semester.objects.create(name='Spring 2026', is_active=False)
        cls.courses, cls.apps, cls.offers = [], [], []
        for term, code in [(cls.now, 'LIVE101'), (cls.next, 'NEXT102'), (cls.old, 'OLD103')]:
            c = Course.objects.create(semester=term, professor=cls.prof, course=code,
                                      course_title=code, class_type='Lecture',
                                      num_tas=1, room_size=30, max_enroll=30)
            a = Application.objects.create(course=c, student=cls.student)
            o = Offer.objects.create(course=c, application=a, recipient=cls.student, sender=cls.prof)
            cls.courses.append(c)
            cls.apps.append(a)
            cls.offers.append(o)
        cls.courses[-1].current_tas.add(cls.student)

    def test_lists_and_dashboards(self):
        for user in [self.student, self.prof, self.admin]:
            self.client.force_login(user)
            for page in ['applications', 'offers', 'dashboard', 'courses']:
                with self.subTest(page=page, user=user.email):
                    response = self.client.get(reverse(page))
                    self.assertContains(response, self.now.name)
                    self.assertNotContains(response, 'OLD103')
                    self.assertNotContains(response, 'NEXT102')
                    if page != 'dashboard':
                        self.assertContains(response, 'LIVE101')

    def test_inactive_and_full(self):
        Course.objects.filter(pk=self.courses[0].pk).update(status=False)
        self.assertEqual(Application.objects.current().count(), 1)
        self.assertEqual(Offer.objects.current().count(), 1)
        Offer.objects.current().update(is_active=False)
        self.assertFalse(Offer.objects.current().exists())
        Offer.objects.update(is_active=True)
        Application.objects.current().update(is_active=False)
        self.assertFalse(Offer.objects.current().exists())
        self.assertEqual(self.student.application_count(), 0)

    def test_stale_links(self):
        self.client.force_login(self.student)
        for page in ['application_detail', 'serve_application_resume', 'edit_application']:
            self.assertEqual(self.client.get(reverse(page, args=[self.apps[-1].pk])).status_code, 404)
        for page in ['accept_offer', 'decline_offer']:
            self.assertEqual(self.client.post(reverse(page, args=[self.offers[-1].pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('semesters')).status_code, 403)
        self.assertEqual(self.client.get(reverse('semester_records', args=[self.old.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('close_semester')).status_code, 403)

    def test_accept_preserves_history(self):
        self.client.force_login(self.student)
        self.apps[0].accept()
        Offer.objects.filter(pk=self.offers[-1].pk).update(status=OfferStatus.ACCEPTED.value)
        self.assertFalse(self.student.has_position())
        self.client.post(reverse('accept_offer', args=[self.offers[0].pk]))
        self.assertTrue(self.student.has_position())
        self.assertEqual(self.student.course_working_for.count(), 2)
        self.assertEqual(self.student.course_working_for.current().get(), self.courses[0])
        self.apps[1].refresh_from_db()
        self.assertEqual(self.apps[1].status, ApplicationStatus.PENDING.value)

    def test_limits(self):
        for _ in range(5):
            Application.objects.create(course=self.courses[-1], student=self.student)
        self.assertEqual(self.student.application_count(), 1)
        for _ in range(4):
            Application.objects.create(course=self.courses[0], student=self.student)
        self.assertFalse(self.student.can_apply())
        self.apps[0].withdraw()
        self.assertTrue(self.student.can_apply())

    def test_rollover(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('semesters')), 'Close semester')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Semester.objects.filter(pk=self.next.pk).update(is_current=True)
        self.assertEqual(self.client.post(reverse('close_semester'), {'semester': self.now.pk}).status_code, 302)
        for model in [Course, Application, Offer]:
            self.assertFalse(model.objects.current().exists())
            self.assertEqual(model.objects.filter(is_active=False).count(), 1)
        self.assertContains(self.client.get(reverse('dashboard')), 'No current semester')
        self.assertContains(self.client.get(reverse('semester_records', args=[self.now.pk])), 'LIVE101')
        self.client.post(reverse('semesters'), {'action': 'activate', 'semester': self.next.pk})
        self.assertEqual(Offer.objects.current().get(), self.offers[1])
        self.assertEqual(self.client.post(reverse('close_semester'), {'semester': self.now.pk}).status_code, 400)
        self.assertTrue(Semester.objects.get(pk=self.next.pk).is_current)

    def test_create(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('semesters'), {'name': ' Spring   2028 '})
        self.assertContains(self.client.get(reverse('create_course')), 'Spring 2028')

    def test_django_admin(self):
        self.admin.is_staff = True
        self.admin.save()
        self.client.force_login(self.admin)
        for model in [Course, Application, Offer]:
            opts = model._meta
            response = self.client.get(reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist'))
            self.assertEqual(response.context['cl'].result_count, 1)

    def test_upload_rollback(self):
        from io import BytesIO
        from openpyxl import Workbook
        self.client.force_login(self.admin)
        book = Workbook()
        book.active.append(['Term','Type','Course','Section','Course Title','Instructors',
                            'RoomName','TimeSlot','MaxEnroll','RoomSize'])
        for term in ['Fall 2026', 'Unknown']:
            book.active.append([term, 'Lecture', 'TEST', '01', 'Sample', 'Lee, Pat', '101', 'MW', 20, 25])
        upload = BytesIO()
        book.save(upload)
        upload.seek(0)
        upload.name = 'classes.xlsx'
        response = self.client.post(reverse('upload_courses'), {'excel_file': upload})
        self.assertRedirects(response, reverse('upload_courses'))
        self.assertFalse(Course.objects.filter(course='TEST').exists())

    def test_inactive_course_and_mismatched_offer(self):
        Offer.objects.filter(pk=self.offers[0].pk).update(application=self.apps[1])
        self.assertFalse(Offer.objects.current().exists())
        Course.objects.current().update(is_active=False)
        self.assertFalse(Application.objects.current().exists())
        self.assertFalse(Course.objects.current().exists())

    def test_non_lecture_sections_and_decisions(self):
        for section in ['A', 'B']:
            course = Course.objects.create(semester=self.now, course='LAB', class_type='Lab',
                                           section=section, num_tas=1, max_enroll=10, room_size=10)
            Application.objects.create(course=course, student=self.student)
        self.assertEqual(self.student.application_count(), 2)
        self.apps[0].reject()
        self.assertEqual(self.student.application_count(), 1)
        self.assertEqual(self.student.applications.current().count(), 3)

    def test_evaluation_choices(self):
        from evaluations.forms import TAEvaluationForm
        form = TAEvaluationForm(professor=self.prof)
        self.assertFalse(form.fields['ta'].queryset.exists())
        self.assertEqual(form.fields['course'].queryset.get(), self.courses[0])
        self.courses[0].current_tas.add(self.student)
        form = TAEvaluationForm(professor=self.prof)
        self.assertEqual(form.fields['ta'].queryset.get(), self.student)

    def test_close_keeps_evaluation_link_for_assigned_professor(self):
        from main.models import Notification
        from evaluations.models import TAEvaluation
        course = self.courses[0]
        course.current_tas.add(self.student)
        course.status = False
        course.save()
        self.client.force_login(self.admin)
        self.client.post(reverse('close_semester'), {'semester': self.now.pk})
        link = Notification.objects.get(user=self.prof).target_url
        self.client.force_login(self.prof)
        form = self.client.get(link).context['form']
        self.assertEqual(form.fields['course'].queryset.get(), course)
        scores = {f'rating_{k}': 4 for k in [
            'punctuality', 'communication', 'technical', 'professionalism', 'overall'
        ]}
        response = self.client.post(link, dict(scores, ta=self.student.pk, course=course.pk))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TAEvaluation.objects.get().course, course)
        self.assertFalse(self.client.get(reverse('evaluations:list')).context['evaluations'].exists())

    def test_offer_capacity_scoped_to_current_application(self):
        course = self.courses[0]
        self.assertFalse(course.has_ta_offer_capacity())
        self.apps[0].is_active = False
        self.apps[0].save()
        self.assertTrue(course.has_ta_offer_capacity())

    def test_duplicate_course_import(self):
        from io import BytesIO
        from openpyxl import Workbook
        self.client.force_login(self.admin)
        book = Workbook()
        book.active.append(['Term', 'Type', 'Course', 'Section', 'Course Title',
                            'Instructors', 'RoomName', 'TimeSlot', 'MaxEnroll', 'RoomSize'])
        for term, kind, code, section in [
            ('Fall 2026', 'Lecture', 'CS100', '01'),
            ('fall  2026', ' lecture ', ' cs100 ', '01'),
            ('Fall 2026', 'Lecture', 'CS100', '02'),
            ('Fall 2026', 'Lab', 'CS100', '01'),
            ('Spring 2027', 'Lecture', 'CS100', '01'),
        ]:
            book.active.append([term, kind, code, section, 'Sample', 'Lee, Pat', '101', 'MW', 20, 25])

        def upload():
            data = BytesIO()
            book.save(data)
            data.seek(0)
            data.name = 'classes.xlsx'
            return self.client.post(reverse('upload_courses'), {'excel_file': data}, follow=True)

        self.assertContains(upload(), 'Courses added: 4. Duplicates skipped: 1.')
        self.assertFalse(CustomUser.objects.get(email="Pat.Lee@bc.edu").has_usable_password())
        catalog = Course.objects.filter(course='CS100')
        ids = set(catalog.values_list('pk', flat=True))
        catalog.update(room_name='Edited', status=False)
        self.assertContains(upload(), 'Courses added: 0. Duplicates skipped: 5.')
        self.assertEqual(set(catalog.values_list('pk', flat=True)), ids)
        self.assertEqual(catalog.filter(room_name='Edited', status=False).count(), 4)

    def close_current(self):
        from courses.models import SemesterClosure
        self.client.force_login(self.admin)
        response = self.client.post(reverse('close_semester'), {'semester': self.now.pk})
        self.assertRedirects(response, reverse('semesters'))
        return SemesterClosure.objects.get(semester=self.now)

    def test_reopen_preserves_decisions_assignment_capacity_and_inactive_rows(self):
        from main.models import Notification
        from unittest.mock import patch
        c, a, o = self.courses[0], self.apps[0], self.offers[0]
        c.current_tas.add(self.student)
        c.status = False
        c.save()
        a.confirm()
        o.status = OfferStatus.ACCEPTED.value
        o.save()
        unused = Course.objects.create(semester=self.now, course='HIDDEN', is_active=False,
                                       num_tas=1, max_enroll=1, room_size=1, status=False)
        hidden = Application.objects.create(course=c, student=self.student, is_active=False)
        other = Offer.objects.create(course=c, application=a, sender=self.prof,
                                     recipient=self.student, is_active=False)
        self.client.force_login(self.admin)
        summary = self.client.get(reverse('review_close', args=[self.now.pk]))
        for key in ['course_count', 'application_count', 'offer_count']:
            self.assertEqual(summary.context[key], 1)
        snapshot = self.close_current()
        count = Notification.objects.count()
        url = reverse('reopen_semester', args=[self.now.pk])
        self.assertContains(self.client.get(url), 'Reopen semester')
        with patch('main.utils.send_notification_email') as send:
            result = self.client.post(url, {'mode': 'current', 'closure': snapshot.pk, 'previous': ''})
            self.assertRedirects(result, reverse('semesters'))
            send.assert_not_called()
        self.assertEqual(Notification.objects.count(), count)
        for row in [c, a, o, hidden, other, unused]:
            row.refresh_from_db()
        self.assertTrue(c.is_active and a.is_active and o.is_active)
        self.assertFalse(c.status or hidden.is_active or other.is_active or unused.is_active)
        self.assertEqual(a.status, ApplicationStatus.CONFIRMED.value)
        self.assertEqual(o.status, OfferStatus.ACCEPTED.value)
        self.assertEqual(c.current_tas.get(), self.student)
        self.assertEqual(Course.objects.current().get(), c)
        self.assertEqual(self.client.post(url, {'mode': 'available', 'closure': snapshot.pk}).status_code, 404)

    def test_reopen_as_available(self):
        snapshot = self.close_current()
        self.client.post(reverse('semesters'), {'action': 'activate', 'semester': self.next.pk})
        response = self.client.post(reverse('reopen_semester', args=[self.now.pk]),
                                    {'mode': 'available', 'closure': snapshot.pk})
        self.assertRedirects(response, reverse('semesters'))
        self.assertEqual(Course.objects.current().get(), self.courses[1])
        self.assertTrue(Course.objects.get(pk=self.courses[0].pk).status)
        self.assertTrue(Semester.objects.get(pk=self.now.pk).is_active)

    def test_reopen_switch_and_stale_form(self):
        snapshot = self.close_current()
        url = reverse('reopen_semester', args=[self.now.pk])
        self.client.post(reverse('semesters'), {'action': 'activate', 'semester': self.next.pk})
        data = {'closure': snapshot.pk, 'mode': 'current', 'previous': ''}
        self.assertEqual(self.client.post(url, data).status_code, 400)
        data['previous'] = self.next.pk
        self.assertRedirects(self.client.post(url, data), reverse('semesters'))
        self.assertEqual(Course.objects.current().get(), self.courses[0])
        self.assertTrue(Semester.objects.get(pk=self.next.pk).is_active)
        self.assertTrue(Offer.objects.get(pk=self.offers[1].pk).is_active)
        self.close_current()
        data['previous'] = ''
        self.assertEqual(self.client.post(url, data).status_code, 400)

    def test_reopen_missing_record_rolls_back(self):
        snapshot = self.close_current()
        self.offers[0].delete()
        response = self.client.post(reverse('reopen_semester', args=[self.now.pk]),
                                    {'mode': 'available', 'closure': snapshot.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Course.objects.get(pk=self.courses[0].pk).is_active)
        self.assertFalse(Application.objects.get(pk=self.apps[0].pk).is_active)

    def test_reopen_permissions_and_old_archives(self):
        snapshot = self.close_current()
        self.assertContains(self.client.get(reverse('semesters')), 'No restore point')
        self.assertEqual(self.client.get(reverse('reopen_semester', args=[self.old.pk])).status_code, 404)
        url = reverse('reopen_semester', args=[self.now.pk])
        for user in [self.student, self.prof]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {'mode': 'available', 'closure': snapshot.pk}).status_code, 403)

    def test_edit_semester_preserves_links_and_state(self):
        self.client.force_login(self.admin)
        url = reverse('edit_semester', args=[self.now.pk])
        response = self.client.post(url, {'name': '  Fall   2026 ', 'start_date': '2026-09-02',
                                          'end_date': '2026-12-21', 'is_current': False})
        self.assertRedirects(response, reverse('semesters'))
        self.assertContains(self.client.get(url), 'value="2026-09-02"')
        self.client.post(url, {'name': 'Autumn 2026'})
        self.now.refresh_from_db()
        self.assertTrue(self.now.is_current)
        self.assertEqual(Application.objects.current().get().semester.name, 'Autumn 2026')
        self.assertEqual(Offer.objects.current().get().semester.pk, self.now.pk)
        closure = self.close_current()
        self.client.post(url, {'name': 'Autumn term'})
        self.now.refresh_from_db()
        self.assertFalse(self.now.is_active)
        self.assertEqual(self.now.closure.pk, closure.pk)

    def test_invalid_edits_and_permissions(self):
        url = reverse('edit_semester', args=[self.now.pk])
        self.client.force_login(self.prof)
        self.assertEqual(self.client.post(url, {'name': 'Forbidden'}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.post(url, {'name': ' spring  2027 '}), 'already exists')
        response = self.client.post(url, {'name': 'Changed', 'start_date': '2027-03-01',
                                          'end_date': '2027-01-01'})
        self.assertContains(response, 'End date must be on or after')
        self.now.refresh_from_db()
        self.assertEqual(self.now.name, 'Fall 2026')

    def test_destination_override_and_duplicates(self):
        from io import BytesIO
        from openpyxl import Workbook
        self.client.force_login(self.admin)
        url = reverse('upload_courses')
        page = self.client.get(url)
        self.assertContains(page, 'Fall 2026 (Current)')
        self.assertContains(page, 'Spring 2027 (Available)')
        self.assertNotContains(page, str(self.old.pk))
        book = Workbook()
        book.active.append(['Term', 'Type', 'Course', 'Section', 'Course Title', 'Instructors',
                            'RoomName', 'TimeSlot', 'MaxEnroll', 'RoomSize'])
        for term, code in [('Spring 2026', 'CS101'), ('Fall 2026', 'CS101'), (None, 'CS102')]:
            book.active.append([term, 'Lecture', code, '01', 'Sample', 'Lee, Pat', '101', 'MW', 20, 25])

        def upload(destination):
            file = BytesIO()
            book.save(file)
            file.seek(0)
            file.name = 'old.xlsx'
            return self.client.post(url, {'excel_file': file, 'destination': destination}, follow=True)

        self.assertContains(upload(self.old.pk), 'Choose a current or available semester')
        self.assertEqual(upload('invalid-id').status_code, 200)
        self.assertEqual(Course.objects.count(), 3)
        first = upload(self.next.pk)
        self.assertRedirects(first, reverse('semester_records', args=[self.next.pk]))
        self.assertContains(first, 'Courses added: 2. Duplicates skipped: 1.')
        self.assertContains(upload(self.next.pk), 'Courses added: 0. Duplicates skipped: 3.')
        self.assertEqual(self.next.courses.count(), 3)
        self.assertEqual(Course.objects.current().get(), self.courses[0])
        self.assertEqual(self.old.courses.count(), 1)

    def test_dual_role_scopes_and_switch(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('change_user_role', args=[self.prof.pk]), {'role': 'admin_instructor'})
        self.prof.refresh_from_db()
        self.assertTrue(self.prof.professor and self.prof.is_superuser)
        self.client.force_login(self.prof)
        self.assertContains(self.client.get(reverse('dashboard')), 'Admin view')
        Application.objects.current().update(course=self.courses[0])
        Course.objects.filter(pk=self.courses[0].pk).update(professor=self.admin)
        self.assertContains(self.client.get(reverse('applications')), 'LIVE101')
        self.client.post(reverse('switch_role'), {'role': 'instructor'})
        self.assertNotContains(self.client.get(reverse('applications')), 'LIVE101')
        self.assertNotContains(self.client.get(reverse('courses')), 'Manage semesters')
        self.assertFalse(self.client.get(reverse('courses'), {'view':'staffing'}).context['staffing_view'])
        self.assertRedirects(self.client.post(reverse('switch_role'), {'role':'admin','next':'https://example.invalid/'}),reverse('dashboard'))
        self.assertContains(self.client.get(reverse('applications')), 'LIVE101')

    def test_status_filters_and_labels(self):
        self.client.force_login(self.prof)
        Application.objects.current().update(status=ApplicationStatus.ACCEPTED.value)
        Offer.objects.current().update(status=OfferStatus.ACCEPTED.value)
        for page, param, label in [('applications','offer_sent','Offer sent'), ('offers','accepted','Accepted')]:
            response = self.client.get(reverse(page), {'status':param})
            self.assertContains(response, 'LIVE101')
            self.assertContains(response, label)
            self.assertNotContains(response,'NEXT102')
            self.assertNotContains(self.client.get(reverse(page),{'status':'pending'}),'LIVE101')
        self.client.force_login(self.student)
        self.client.post(reverse('switch_role'), {'role':'admin'})
        self.assertNotIn('role_view', self.client.session)
        self.assertContains(self.client.get(reverse('applications'),{'status':'pending'}),'LIVE101')
        self.assertNotContains(self.client.get(reverse('offers')), 'name="status"')

    def test_staffing_export_full_current_only(self):
        from io import BytesIO
        from openpyxl import load_workbook
        self.client.force_login(self.admin)
        self.courses[0].current_tas.add(self.student)
        Course.objects.current().update(status=False)
        Application.objects.current().update(status=ApplicationStatus.CONFIRMED.value)
        Offer.objects.current().update(is_active=False)
        opts = {'view':'staffing','status':'active','staffing_state':'fully_staffed'}
        page = self.client.get(reverse('courses'), opts)
        self.assertContains(page,'LIVE101')
        self.assertEqual(page.context['total_confirmed'],1)
        self.assertEqual(page.context['total_pending_offers'],0)
        response = self.client.get(reverse('export_schedule'),opts)
        rows = list(load_workbook(BytesIO(response.content)).active.values)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1][2],'LIVE101')
        self.assertEqual(rows[1][11],1)
        self.assertEqual(rows[1][-2:],(0,0))
        self.assertRedirects(self.client.get(reverse('export_schedule'),{'term':self.old.name}),reverse('courses'))
        self.client.force_login(self.prof)
        self.assertFalse(self.client.get(reverse('courses'),opts).context['staffing_view'])

    def test_staffing_pending_and_inactive(self):
        self.client.force_login(self.admin)
        params = {'view':'staffing','staffing_state':'pending_offers'}
        response = self.client.get(reverse('courses'),params)
        self.assertEqual(response.context['total_pending_offers'],1)
        self.assertEqual(response.context['total_open'],0)
        Offer.objects.current().update(is_active=False)
        self.assertEqual(self.client.get(reverse('courses'),params).context['rows'],[])
        Course.objects.current().update(is_active=False)
        self.assertEqual(self.client.get(reverse('courses'),{'view':'staffing'}).context['rows'],[])

    def test_semester_chronology(self):
        self.client.force_login(self.admin)
        self.assertEqual(list(self.client.get(reverse('semesters')).context['semesters']),[self.next,self.now,self.old])
