from django.contrib import admin

from .models import Course, Semester


class CurrentAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        return super().get_queryset(request).current()

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        related = db_field.remote_field.model
        if related is Semester:
            kwargs['queryset'] = Semester.objects.filter(is_current=True)
        elif hasattr(related.objects, 'current'):
            kwargs['queryset'] = related.objects.current()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Course)
class CourseAdmin(CurrentAdmin):
    list_display = ['course', 'section', 'semester', 'status']
