from django.contrib import admin

from courses.admin import CurrentAdmin
from .models import Application


@admin.register(Application)
class ApplicationAdmin(CurrentAdmin):
    list_display = ['course', 'semester', 'student', 'status']
