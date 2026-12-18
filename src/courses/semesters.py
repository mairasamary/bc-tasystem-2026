from main.terms import semester_order
from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from applications.models import Application
from offers.models import Offer
from .forms import TAILWIND_INPUT
from .models import Course, Semester, SemesterClosure


def semester_context(request):
    if request.user.is_authenticated:
        return {'current_semester': Semester.objects.filter(is_current=True).first()}
    return {}


def semester_write(view):
    """Serialize POSTs with semester closure and concurrent offer decisions."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method != 'POST':
            return view(request, *args, **kwargs)
        with transaction.atomic():
            list(Semester.objects.select_for_update().order_by('pk').values_list('pk', flat=True))
            return view(request, *args, **kwargs)
    return wrapped


class SemesterForm(forms.ModelForm):
    class Meta:
        model = Semester
        fields = ['name', 'start_date', 'end_date']
        widgets = {
            'name': forms.TextInput(attrs={'class': TAILWIND_INPUT}),
            **{key: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': TAILWIND_INPUT})
               for key in ('start_date', 'end_date')},
        }

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if Semester.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This semester already exists.')
        return name

    def clean(self):
        data = super().clean()
        start, end = data.get('start_date'), data.get('end_date')
        if start and end and end < start:
            self.add_error('end_date', 'End date must be on or after the start date.')
        return data


@login_required
@semester_write
def edit(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    semester = get_object_or_404(Semester, pk=pk)
    original_name = semester.name
    form = SemesterForm(request.POST if request.method == 'POST' else None, instance=semester)
    if request.method == 'POST' and form.is_valid():
        semester.save(update_fields=['name', 'start_date', 'end_date'])
        messages.success(request, f'Saved changes to {semester.name}.')
        return redirect('semesters')
    return render(request, 'edit_semester.html', {'form': form, 'original_name': original_name})


@login_required
@semester_write
def manage(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    form = SemesterForm()
    if request.method == 'POST':
        if request.POST.get('action') == 'activate':
            semester = get_object_or_404(Semester, pk=request.POST.get('semester'), is_active=True)
            if Semester.objects.filter(is_current=True).exists():
                messages.error(request, 'Close the current semester first.')
            else:
                semester.is_current = True
                try:
                    with transaction.atomic():
                        semester.save(update_fields=['is_current'])
                except IntegrityError:
                    messages.error(request, 'Another semester was just activated.')
                else:
                    messages.success(request, f'{semester} is now current.')
            return redirect('semesters')
        form = SemesterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Semester created. Activate it when ready.')
            return redirect('semesters')
    return render(request, 'semesters.html', {'form': form, 'semesters': sorted(Semester.objects.select_related('closure'), key=semester_order, reverse=True)})


@login_required
@require_POST
@semester_write
def close(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    semester = Semester.objects.filter(is_current=True).first()
    if not semester or str(semester.pk) != request.POST.get('semester'):
        return HttpResponseBadRequest('The current semester changed. Refresh and try again.')
    def ids(queryset):
        return [str(pk) for pk in queryset.values_list('pk', flat=True)]

    # Capture the actual flags, including courses already full at closing time.
    SemesterClosure.objects.create(
        semester=semester,
        active_courses=ids(semester.courses.filter(is_active=True)),
        open_courses=ids(semester.courses.filter(status=True)),
        active_applications=ids(Application.objects.filter(course__semester=semester, is_active=True)),
        active_offers=ids(Offer.objects.filter(course__semester=semester, is_active=True)),
    )
    request_evaluations(semester.courses.filter(is_active=True).select_related(
        "professor").prefetch_related("current_tas"))
    Offer.objects.filter(course__semester=semester).update(is_active=False)
    Application.objects.filter(course__semester=semester).update(is_active=False)
    Course.objects.filter(semester=semester).update(is_active=False, status=False)
    semester.is_current = semester.is_active = False
    semester.save(update_fields=['is_current', 'is_active'])
    messages.success(request, f'{semester} archived.')
    return redirect('semesters')


@login_required
@require_GET
def review_close(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    semester = get_object_or_404(Semester, pk=pk, is_current=True)
    return render(request, 'semester_confirmation.html', {
        'semester': semester,
        'course_count': semester.courses.filter(is_active=True).count(),
        'application_count': Application.objects.filter(course__semester=semester, is_active=True).count(),
        'offer_count': Offer.objects.filter(course__semester=semester, is_active=True).count(),
    })


@login_required
@semester_write
def reopen(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    semester = get_object_or_404(Semester, pk=pk, is_active=False)
    closure = get_object_or_404(SemesterClosure, semester=semester)
    if request.method == 'GET':
        return render(request, 'semester_confirmation.html', {
            'semester': semester, 'closure': closure,
            'course_count': len(closure.active_courses),
            'application_count': len(closure.active_applications),
            'offer_count': len(closure.active_offers),
        })
    choice = request.POST.get('mode')
    if (request.method != 'POST' or choice not in ('available', 'current')
            or request.POST.get('closure') != str(closure.pk)):
        return HttpResponseBadRequest('Refresh the semester list and confirm this closure again.')

    current = Semester.objects.filter(is_current=True).first()
    if choice == 'current' and request.POST.get('previous') != (str(current.pk) if current else ''):
        return HttpResponseBadRequest('The current semester changed. Refresh and confirm again.')

    # Never recreate deleted records or apply flags to another semester.
    groups = [
        (semester.courses.all(), closure.active_courses, 'is_active'),
        (semester.courses.all(), closure.open_courses, 'status'),
        (Application.objects.filter(course__semester=semester), closure.active_applications, 'is_active'),
        (Offer.objects.filter(course__semester=semester), closure.active_offers, 'is_active'),
    ]
    for queryset, keys, field in groups:
        if queryset.filter(pk__in=keys).update(**{field: True}) != len(keys):
            transaction.set_rollback(True)
            return HttpResponseBadRequest('Archived records changed. Reopening cancelled.')
    semester.is_active = True
    semester.is_current = choice == 'current'
    if semester.is_current and current:
        current.is_current = False
        current.save(update_fields=['is_current'])
    semester.save(update_fields=['is_active', 'is_current'])
    closure.delete()
    state = 'current' if semester.is_current else 'available'
    messages.success(request, f'{semester} reopened and marked {state}. No notifications sent.')
    return redirect('semesters')


@login_required
@require_GET
def records(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    semester = get_object_or_404(Semester, pk=pk)
    return render(request, 'semester_records.html', {
        'semester': semester,
        'courses': semester.courses.order_by('course', 'section'),
        'apps': Application.objects.filter(course__semester=semester).select_related('student', 'course'),
        'offers': Offer.objects.filter(course__semester=semester).select_related('recipient', 'course'),
    })


def request_evaluations(open_courses):
    from django.urls import reverse
    from evaluations.models import TAEvaluation
    from main.notifications import create_notification
    from main.utils import app_site_absolute_url, send_notification_email

    # Map: professor_id -> {prof, pairs[(ta_id, course_id)]}
    professor_to_pairs = {}
    ta_ids = set()
    closed_course_ids = {c.id for c in open_courses}

    for course in open_courses:
        professor = course.professor
        if not professor:
            continue
        bucket = professor_to_pairs.setdefault(professor.id, {"prof": professor, "pairs": []})
        for ta in course.current_tas.all():
            bucket["pairs"].append((ta.id, course.id))
            ta_ids.add(ta.id)

    # Only notify professors who actually have at least one TA in a course being closed.
    if not professor_to_pairs:
        return

    existing_evals = set(
        TAEvaluation.objects.filter(
            reviewer_id__in=list(professor_to_pairs.keys()),
            ta_id__in=list(ta_ids),
            course_id__in=list(closed_course_ids),
        ).values_list("reviewer_id", "ta_id", "course_id")
    )

    for professor_id, bucket in professor_to_pairs.items():
        professor = bucket["prof"]
        pairs = bucket["pairs"]
        if not pairs:
            continue

        # Prefer a link to a missing evaluation; if all are already reviewed, fall back to the first pair.
        missing_pair = next(
            ((ta_id, course_id) for (ta_id, course_id) in pairs if (professor_id, ta_id, course_id) not in existing_evals),
            None,
        )
        link_ta_id, link_course_id = missing_pair or pairs[0]

        target_url = (
            f"{reverse('evaluations:create')}?ta_id={link_ta_id}&course_id={link_course_id}"
        )

        create_notification(
            user=professor,
            title="TA evaluations requested (optional written feedback)",
            target_url=target_url,
        )

        if professor.email:
            send_notification_email(
                subject="TA Evaluation Request",
                recipients=professor.email,
                message_lines=[
                    f"Dear {professor.get_full_name()},",
                    "The semester has been closed. Please leave TA evaluations for your TAs below.",
                    f"Review link: {app_site_absolute_url(target_url)}",
                    "Written feedback is optional.",
                ],
            )
