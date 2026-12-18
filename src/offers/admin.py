from django.contrib import admin

from courses.admin import CurrentAdmin
from .models import Offer


@admin.register(Offer)
class OfferAdmin(CurrentAdmin):
    list_display = ['course', 'semester', 'recipient', 'status']
