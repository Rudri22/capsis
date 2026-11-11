"""A separate, explicitly synthetic semester for the coordinated review workflow."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Course, Request, Section, Student, Term
from workflow.models import ReviewFacts, Semester, StudentAccess


class Command(BaseCommand):
    help = "Create an isolated synthetic workflow semester; never deletes existing data."

    @transaction.atomic
    def handle(self, *args, **options):
        if Term.objects.filter(code="909920").exists():
            raise CommandError("Demo semester 909920 already exists; no records were changed.")
        term = Term.objects.create(code="909920", name="Workflow demonstration", term_type="spring")
        Semester.objects.create(
            term=term,
            forms_open=False,
            enrollment_complete=True,
            resource_reviewed=True,
            evidence="Synthetic demo only; not department approval.",
            registration_deadline=timezone.now() + timedelta(days=14),
        )
        a, _ = Course.objects.get_or_create(
            code="DEMO 401", defaults={"title": "Synthetic course", "level": 400}
        )
        b, _ = Course.objects.get_or_create(
            code="DEMO 402", defaults={"title": "Synthetic course", "level": 400}
        )
        c, _ = Course.objects.get_or_create(
            code="DEMO 403", defaults={"title": "Synthetic course", "level": 400}
        )
        elective, _ = Course.objects.get_or_create(
            code="DEMO 404", defaults={"title": "Synthetic elective", "level": 400}
        )

        def section(course, crn, number, days, start, cap):
            return Section.objects.create(
                term=term,
                course=course,
                crn=crn,
                number=number,
                days=days,
                start_minute=start,
                end_minute=start + 50,
                capacity=cap,
                room_capacity=max(cap, 10),
            )

        a1 = section(a, "D4011", "1", "MWF", 540, 1)
        section(a, "D4012", "2", "TR", 660, 1)
        b1 = section(b, "D4021", "1", "MWF", 780, 1)
        c1 = section(c, "D4031", "1", "TR", 900, 0)
        drop = section(elective, "D4041", "1", "MWF", 780, 10)
        students = []
        for number in (1, 2, 3):
            student, created = Student.objects.get_or_create(
                pseudonym=f"S-WF-DEMO-{number}",
                defaults={"major": "CCE", "class_code": "E4", "class_level": 4},
            )
            if not created:
                raise CommandError("A demo pseudonym already exists; no records changed.")
            username = f"workflow-demo-student-{number}"
            if User.objects.filter(username=username).exists():
                raise CommandError("A demo account already exists; no records changed.")
            user = User.objects.create_user(username, f"workflow-{number}@example.invalid")
            user.set_unusable_password()  # real authenticated identities must be linked by staff
            user.save()
            StudentAccess.objects.create(user=user, student=student)
            students.append(student)
        students[1].current_sections.add(drop)
        for index, (student, course, requested, conditional) in enumerate(
            [
                (students[0], a, a1, False),
                (students[1], a, a1, False),
                (students[1], b, b1, True),
                (students[2], c, c1, False),
            ]
        ):
            row = Request.objects.create(
                term=term,
                student=student,
                course=course,
                requested_section=requested,
                error_type="capacity",
                submitted_at=timezone.now() + timedelta(seconds=index),
            )
            ReviewFacts.objects.create(
                request=row,
                priority=10,
                eligibility_verified=True,
                eligible=True,
                graduation_checked=conditional,
                drop_section=drop if conditional else None,
                evidence="Synthetic example: eligibility and conditional elective review.",
            )
        self.stdout.write(
            self.style.SUCCESS(
                "Created Workflow demonstration: 4 requests, 3 synthetic students. "
                "No mail was sent and existing semesters were not changed."
            )
        )
