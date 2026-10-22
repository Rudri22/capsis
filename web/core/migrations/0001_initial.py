import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Course",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(help_text="Canonical code, e.g. EECE 430", max_length=20, unique=True)),
                ("title", models.CharField(blank=True, max_length=120)),
                ("level", models.PositiveSmallIntegerField(help_text="Hundreds digit x100, e.g. 400")),
                ("is_lab", models.BooleanField(default=False)),
                ("is_grad", models.BooleanField(default=False)),
                ("cross_listed_as", models.CharField(blank=True, max_length=40)),
            ],
            options={"ordering": ["code"]},
        ),
        migrations.CreateModel(
            name="Term",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(help_text="Banner term code, e.g. 202620", max_length=6, unique=True)),
                ("name", models.CharField(help_text="e.g. Spring 2025-2026", max_length=40)),
                ("term_type", models.CharField(choices=[("fall", "Fall"), ("spring", "Spring"), ("summer", "Summer")], max_length=6)),
                ("is_active", models.BooleanField(default=False)),
            ],
            options={"ordering": ["-code"]},
        ),
        migrations.CreateModel(
            name="Section",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("crn", models.CharField(max_length=10)),
                ("number", models.CharField(help_text="Section number, e.g. 1", max_length=5)),
                ("days", models.CharField(blank=True, help_text="Day letters, e.g. MWF or TR", max_length=7)),
                ("start_minute", models.PositiveSmallIntegerField(blank=True, help_text="Minutes after midnight", null=True)),
                ("end_minute", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("instructor", models.CharField(blank=True, max_length=120)),
                ("room", models.CharField(blank=True, max_length=40)),
                ("capacity", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("room_capacity", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("course", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sections", to="core.course")),
                ("term", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sections", to="core.term")),
            ],
            options={"ordering": ["course__code", "number"]},
        ),
        migrations.CreateModel(
            name="Student",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("pseudonym", models.CharField(max_length=20, unique=True)),
                ("major", models.CharField(max_length=10)),
                ("class_code", models.CharField(help_text="E1-E4, GR, PhD", max_length=5)),
                ("class_level", models.PositiveSmallIntegerField(help_text="1-6, ordinal version of class_code")),
                ("current_sections", models.ManyToManyField(blank=True, related_name="enrolled_students", to="core.section")),
            ],
            options={"ordering": ["pseudonym"]},
        ),
        migrations.CreateModel(
            name="Request",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("error_type", models.CharField(choices=[("capacity", "Capacity"), ("class", "Class restriction"), ("prereq", "Pre-requisite / test score"), ("major", "Major restriction")], max_length=10)),
                ("has_petition", models.BooleanField(default=False)),
                ("submitted_at", models.DateTimeField()),
                ("status", models.CharField(choices=[("pending", "Pending"), ("suggested", "Suggestion ready"), ("approved", "Approved"), ("revised", "Approved (revised)"), ("rejected", "Rejected")], default="pending", max_length=10)),
                ("course", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="requests", to="core.course")),
                ("granted_section", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="granted_requests", to="core.section")),
                ("requested_section", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="requests", to="core.section")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="requests", to="core.student")),
                ("term", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="requests", to="core.term")),
            ],
            options={
                "ordering": ["submitted_at"],
                "permissions": [
                    ("decide_request", "Can approve, revise or reject requests"),
                    ("generate_suggestions", "Can run suggestion generation"),
                    ("upload_data", "Can upload request and section files"),
                    ("export_data", "Can export results"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Decision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("approve", "Approve"), ("revise", "Revise"), ("reject", "Reject")], max_length=10)),
                ("previous_status", models.CharField(max_length=10)),
                ("new_status", models.CharField(max_length=10)),
                ("reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="decisions", to="core.request")),
                ("section", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="core.section")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Suggestion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("score", models.FloatField(help_text="Probability-like score in [0, 1]")),
                ("rank", models.PositiveSmallIntegerField()),
                ("model_version", models.CharField(max_length=40)),
                ("reasons", models.JSONField(blank=True, default=list, help_text="Short explanations for staff")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="suggestions", to="core.request")),
                ("section", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="suggestions", to="core.section")),
            ],
            options={"ordering": ["request", "rank"]},
        ),
        migrations.AddConstraint(
            model_name="section",
            constraint=models.UniqueConstraint(fields=("term", "crn"), name="unique_crn_per_term"),
        ),
        migrations.AddConstraint(
            model_name="request",
            constraint=models.UniqueConstraint(fields=("term", "student", "course"), name="one_request_per_student_course"),
        ),
        migrations.AddConstraint(
            model_name="suggestion",
            constraint=models.UniqueConstraint(fields=("request", "section", "model_version"), name="one_score_per_option"),
        ),
    ]
