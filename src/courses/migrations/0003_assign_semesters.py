from django.db import migrations, models


def assign(apps, schema_editor):
    Semester = apps.get_model('courses', 'Semester')
    Course = apps.get_model('courses', 'Course')
    Application = apps.get_model('applications', 'Application')
    Offer = apps.get_model('offers', 'Offer')
    semesters = {}
    for raw in Course.objects.values_list('term', flat=True).distinct().order_by('term'):
        name = ' '.join(raw.split())
        if not name:
            raise ValueError('Fill blank Course.term values before migrating.')
        if name.casefold() not in semesters:
            semesters[name.casefold()] = Semester.objects.create(name=name)
        Course.objects.filter(term=raw).update(semester=semesters[name.casefold()])
    Semester.objects.exclude(courses__is_active=True).update(is_active=False)
    Application.objects.filter(course__is_active=False).update(is_active=False)
    Offer.objects.filter(models.Q(course__is_active=False) |
                         models.Q(application__is_active=False)).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [
        ('courses', '0002_semester_fields'),
        ('applications', '0004_semester_fields'),
        ('offers', '0002_semester_fields'),
    ]
    operations = [
        migrations.RunPython(assign),
        migrations.AlterField(
            model_name='course', name='semester',
            field=models.ForeignKey('courses.Semester', on_delete=models.PROTECT,
                                    related_name='courses'),
        ),
        migrations.RemoveField(model_name='course', name='term'),
    ]
