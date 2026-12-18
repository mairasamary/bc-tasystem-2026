from django.contrib import admin
from .models import TAEvaluation
from courses.models import Course
from courses.admin import CurrentAdmin


@admin.register(TAEvaluation)
class TAEvaluationAdmin(CurrentAdmin):
    def get_queryset(self, request):
        return admin.ModelAdmin.get_queryset(self, request).filter(course__in=Course.objects.current())

    list_display = ["ta", "course", "reviewer", "get_avg_rating", "created_at"]

    @admin.display(description="Avg Rating")
    def get_avg_rating(self, obj):
        return obj.average_rating
    list_filter = [("course", admin.RelatedOnlyFieldListFilter), "reviewer"]
    search_fields = ["ta__first_name", "ta__last_name", "feedback"]
