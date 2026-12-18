from django.db import models
from enum import Enum
import uuid


class OfferStatus(Enum):
    PENDING = 1
    ACCEPTED = 2
    REJECTED = 3


class OfferQuerySet(models.QuerySet):
    def current(self):
        return self.filter(is_active=True, course__is_active=True,
                           course__semester__is_active=True,
                           course__semester__is_current=True,
                           application__is_active=True, application__course=models.F('course'))


class Offer(models.Model):
    objects = OfferQuerySet.as_manager()
    is_active = models.BooleanField(default=True, db_index=True)


    @property
    def semester(self):
        return self.course.semester

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    application = models.ForeignKey(
        'applications.Application', on_delete=models.CASCADE, related_name='offer_application')
    course = models.ForeignKey(
        'courses.Course', on_delete=models.CASCADE, related_name='offer_course')
    recipient = models.ForeignKey(
        'users.CustomUser', on_delete=models.CASCADE, related_name='offer_recipient')
    sender = models.ForeignKey(
        'users.CustomUser', on_delete=models.CASCADE, related_name='offer_sender')

    created_at = models.DateTimeField(auto_now_add=True)
    status = models.IntegerField(choices=[(
        tag.value, tag.name) for tag in OfferStatus], default=OfferStatus.PENDING.value)

    def __str__(self):
        return f'Offer for {self.course} from {self.sender} to {self.recipient}'

    def get_status(self):
        return OfferStatus(self.status).name

    def accept(self):
        self.status = OfferStatus.ACCEPTED.value
        self.application.confirm()
        self.course.current_tas.add(self.recipient)
        # Close course when it reaches full TA capacity (one of two ways courses close)
        if self.course.current_tas.count() >= self.course.num_tas:
            self.course.status = False
        self.course.save()
        self.save()
        from main.ta_hiring import reject_pending_applications_when_course_filled

        reject_pending_applications_when_course_filled(self.course)

    def reject(self):
        self.status = OfferStatus.REJECTED.value
        self.application.reject()
        self.save()

    def reset(self):
        self.status = OfferStatus.PENDING.value
        self.save()
