from django.db import models
from users.models import CustomUser
from django.urls import reverse
from django.db.models import Q
import uuid


class Semester(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-start_date', 'name']
        constraints = [
            models.UniqueConstraint(fields=['is_current'], condition=Q(is_current=True),
                                    name='one_current_semester'),
            models.CheckConstraint(check=Q(is_current=False) | Q(is_active=True),
                                   name='current_semester_active'),
            models.CheckConstraint(check=Q(end_date__gte=models.F('start_date')),
                                   name='semester_dates_ordered'),
        ]

    def __str__(self):
        return self.name


class CourseQuerySet(models.QuerySet):
    def current(self):
        return self.filter(is_active=True, semester__is_current=True,
                           semester__is_active=True).select_related('semester')


class Course(models.Model):
    objects = CourseQuerySet.as_manager()
    semester = models.ForeignKey(Semester, on_delete=models.PROTECT, related_name='courses')

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    class_type = models.CharField(max_length=100)
    course = models.CharField(max_length=100)
    section = models.CharField(max_length=100)
    course_title = models.CharField(max_length=100)
    instructor_first_name = models.CharField(max_length=100)
    instructor_last_name = models.CharField(max_length=100)
    room_name = models.CharField(max_length=100)
    timeslot = models.CharField(max_length=100)
    max_enroll = models.IntegerField()
    room_size = models.IntegerField()
    num_tas = models.IntegerField()
    description = models.CharField(max_length=350, null=True, blank=True)
    status = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    professor = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='courses', null=True, blank=True)

    current_tas = models.ManyToManyField(
        CustomUser, related_name='course_working_for', blank=True)

    has_discussions = models.BooleanField(default=False)

    @property
    def term(self):
        return self.semester.name

    def __str__(self):
        return f"{self.course_title} ({self.section}) - {self.class_type}"

    def get_absolute_url(self):
        return reverse('dashboard')

    def get_object(self):
        return self

    @property
    def ta_fill_percent(self):
        """Percentage of TA slots filled (0-100). Returns 0 if num_tas is 0."""
        if not self.num_tas:
            return 0
        return min(100, int(100 * self.current_tas.count() / self.num_tas))

    def filled_ta_slots_and_pending_offers(self):
        """Seats already assigned plus offers awaiting a student response (counts toward offer cap)."""
        from offers.models import Offer, OfferStatus

        return self.current_tas.count() + Offer.objects.current().filter(
            course=self, status=OfferStatus.PENDING.value
        ).count()

    def has_ta_offer_capacity(self):
        """True if the professor may send another TA offer for this course."""
        if not self.num_tas:
            return False
        return self.filled_ta_slots_and_pending_offers() < self.num_tas


class CourseQuestion(models.Model):
    """A custom question added by a professor for their course application."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='custom_questions')
    question_text = models.CharField(max_length=300)
    is_required = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.course.course} — {self.question_text[:60]}"

    @property
    def has_answers(self):
        return self.answers.exists()

class SemesterClosure(models.Model):
    """Only the latest, still reversible closure for a semester."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    semester = models.OneToOneField(Semester, on_delete=models.CASCADE, related_name="closure")
    closed_at = models.DateTimeField(auto_now_add=True)
    active_courses = models.JSONField()
    open_courses = models.JSONField()
    active_applications = models.JSONField()
    active_offers = models.JSONField()
