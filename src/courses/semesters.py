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
from .models import Course, Semester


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
            list(Semester.objects.select_for_update().filter(is_active=True).order_by('pk'))
            return view(request, *args, **kwargs)
    return wrapped


class SemesterForm(forms.ModelForm):
    class Meta:
        model = Semester
        fields = ['name', 'start_date', 'end_date']
        widgets = {
            'name': forms.TextInput(attrs={'class': TAILWIND_INPUT}),
            **{key: forms.DateInput(attrs={'type': 'date', 'class': TAILWIND_INPUT})
               for key in ('start_date', 'end_date')},
        }

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if Semester.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError('This semester already exists.')
        return name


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
    return render(request, 'semesters.html', {'form': form, 'semesters': Semester.objects.all()})


@login_required
@require_POST
@semester_write
def close(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    semester = Semester.objects.filter(is_current=True).first()
    if not semester or str(semester.pk) != request.POST.get('semester'):
        return HttpResponseBadRequest('The current semester changed. Refresh and try again.')
    Offer.objects.filter(course__semester=semester).update(is_active=False)
    Application.objects.filter(course__semester=semester).update(is_active=False)
    Course.objects.filter(semester=semester).update(is_active=False, status=False)
    semester.is_current = semester.is_active = False
    semester.save(update_fields=['is_current', 'is_active'])
    messages.success(request, f'{semester} archived.')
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
