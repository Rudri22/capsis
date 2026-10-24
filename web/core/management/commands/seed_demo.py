"""Fill one real semester with believable demo data (SCRUM-21).

    python manage.py seed_demo [--term 202620] [--requests 300] [--reset] [--seed 21]

--term is one of the four semesters in the department data: 202520, 202610, 202620, 202710.
Courses and sections are that semester's real EECE timetable (_demo_terms.py): every course,
with each section's CRN, days, times, room, capacity and room capacity. On top of it the command
generates 200 pseudonymous students with clash-free current schedules, the requested number of
course requests in the real error mix, and the demo users staff1 and admin1.

The proportions below (error mix, majors, classes, requests per student, timing) are aggregate
statistics from the same four semesters, and course popularity is that semester's request count
per course. No student, request or instructor record is copied: students and requests are
generated, and instructors appear only as "Demo Instructor <n>".

Repeat runs: if the term already has sections or requests the command stops without changing
anything; --reset first deletes that term's sections and requests (with their suggestions and
decisions) and any demo students left without data. Courses are shared and only updated.
The same --seed always produces the same data; only newly created users receive a password.
"""

import random
import re
import secrets
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.roles import ADMIN, STAFF
from accounts.setup import ensure_roles
from core.models import Course, Request, Section, Student, Term

from ._demo_terms import TERMS as REAL_TERMS

STUDENTS = 200
CAPACITY_SHARE = 0.87
# Split of the non-capacity requests across four semesters: class 72%, prereq 22%, major 6%.
RESTRICTED_SHARES = [(Request.ErrorType.CLASS, 0.72), (Request.ErrorType.PREREQ, 0.22)]
PSEUDONYM = re.compile(r"^S-[0-9a-f]{6}demo$")
ALL = ("CCE", "ECE", "CSE")
SOFTWARE = ("CCE", "CSE")
HARDWARE = ("CCE", "ECE")
# Courses mostly taken by one side of the department (the rest are open to all three majors).
SOFTWARE_COURSES = {
    "332", "334", "338", "430", "430L", "432", "433", "435L", "437", "439",
    "503G", "503J", "503M", "503O", "503Q",
}  # fmt: skip
HARDWARE_COURSES = {
    "310", "310L", "311", "312", "312L", "370", "380", "380L", "411", "412", "442", "442L",
    "460", "460L", "461", "462L", "466", "470", "470L", "471", "471L", "473", "474", "475",
    "476", "478", "479", "480", "480L", "481", "482", "484", "486", "487", "488",
}  # fmt: skip

# Which course levels each class normally takes (anything above is a class restriction).
LEVELS = {
    "E1": (200,),
    "E2": (200, 300),
    "E3": (300, 400, 500),  # juniors already take 503x special topics
    "E4": (400, 500, 600),  # seniors also take graduate electives and 6xx labs
    "GR": (500, 600, 700),
    "PhD": (600, 700),
}
# (class code, class level, share in %)
SPRING_CLASSES = [
    ("E1", 1, 8), ("E2", 2, 25), ("E3", 3, 40), ("E4", 4, 21), ("GR", 5, 4), ("PhD", 6, 2),
]  # fmt: skip
# By Fall students have moved up a year ("E2 going to E3" on the form), so almost no E1.
FALL_CLASSES = [
    ("E1", 1, 1), ("E2", 2, 23), ("E3", 3, 48), ("E4", 4, 23), ("GR", 5, 3), ("PhD", 6, 2),
]  # fmt: skip
SEASONS = {
    "10": {"type": "fall", "label": "Fall", "classes": FALL_CLASSES},
    "20": {"type": "spring", "label": "Spring", "classes": SPRING_CLASSES},
}
MAJOR_MIX = [("CCE", 53), ("ECE", 24), ("CSE", 23)]
SCHEDULE_SIZES = [(2, 14), (3, 35), (4, 34), (5, 15), (1, 2)]  # EECE sections per student
REQUESTS_PER_STUDENT = [(1, 60), (2, 28), (3, 7), (4, 3), (5, 2)]
# Only used where the timetable leaves a capacity or room capacity blank.
ROOM_SIZES = [(40, 15), (42, 13), (45, 13), (48, 14), (60, 31), (80, 16)]
DAY_WEIGHTS = [70, 8, 7, 2, 3, 3, 5]  # two thirds arrive on the day the form opens
HOUR_WEIGHTS = {0: 2, 1: 1, 8: 6, 9: 10, 10: 9, 11: 9, 12: 9, 13: 8, 14: 6, 15: 6, 16: 5,
                17: 3, 18: 3, 19: 3, 20: 4, 21: 4, 22: 3, 23: 3}  # fmt: skip


class Command(BaseCommand):
    help = "Fill a real semester with its timetable plus synthetic students, requests and users."

    def add_arguments(self, parser):
        parser.add_argument(
            "--term", default="202620", help=f"One of {', '.join(REAL_TERMS)} (default 202620)"
        )
        parser.add_argument("--requests", type=int, default=300, help="Requests to create")
        parser.add_argument(
            "--reset", action="store_true", help="Replace this term's existing data first"
        )
        parser.add_argument("--seed", type=int, default=21, help="Random seed (default 21)")

    def handle(self, *args, **options):
        code, count = options["term"], options["requests"]
        if code not in REAL_TERMS:
            raise CommandError(f"Use one of the real terms: {', '.join(REAL_TERMS)}.")
        if not 1 <= count <= 2000:
            raise CommandError("--requests must be between 1 and 2000.")
        self.rng = random.Random(f"{options['seed']}-{code}")

        with transaction.atomic():
            term = self.make_term(code)
            existing = (term.sections.count(), term.requests.count())
            if any(existing) and not options["reset"]:
                raise CommandError(
                    f"{term} already has {existing[0]} sections and {existing[1]} requests. "
                    "Re-run with --reset to replace them."
                )
            if options["reset"]:
                self.reset(term)
            courses = self.make_courses(REAL_TERMS[code]["courses"])
            sections = self.make_sections(term, courses)
            students = self.make_students(sections, term.season["classes"])
            requests = self.make_requests(term, courses, sections, students, count)
            created_users, password = self.make_users()

        mix = {label: 0 for label in Request.ErrorType.labels}
        for r in requests:
            mix[r.get_error_type_display()] += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {term} ({term.code}): {len(courses)} courses, {len(sections)} sections, "
                f"{len(students)} students, {len(requests)} requests."
            )
        )
        self.stdout.write("Request mix: " + ", ".join(f"{k} {v}" for k, v in mix.items()))
        if created_users:
            self.stdout.write(
                f"Created demo users {', '.join(created_users)}, password: {password}"
            )
        self.stdout.write("Existing user passwords, roles and staff flags are left unchanged.")

    def make_term(self, code):
        season = SEASONS[code[4:]]
        year = int(code[:4])
        term, _ = Term.objects.get_or_create(
            code=code,
            defaults={"name": f"{season['label']} {year - 1}-{year}", "term_type": season["type"]},
        )
        # The overview shows the active term, so the seeded term becomes the active one.
        Term.objects.exclude(pk=term.pk).update(is_active=False)
        Term.objects.filter(pk=term.pk).update(is_active=True)
        term.season = season
        opens = datetime(*REAL_TERMS[code]["opens"])  # when that term's request form opened
        term.form_opens = opens.replace(tzinfo=ZoneInfo(settings.TIME_ZONE))
        return term

    def reset(self, term):
        Request.objects.filter(term=term).delete()
        Section.objects.filter(term=term).delete()
        orphans = Student.objects.filter(
            pseudonym__regex=PSEUDONYM.pattern, requests__isnull=True, current_sections__isnull=True
        )
        orphans.delete()

    def make_courses(self, catalog):
        courses = []
        for code, title, cross, weight, sections in catalog:
            number = code.split()[1]
            level = int(number[0]) * 100
            course, _ = Course.objects.update_or_create(
                code=code,
                defaults={
                    "title": title,
                    "level": level,
                    "is_lab": code.endswith("L"),
                    "is_grad": level >= 600,
                    "cross_listed_as": cross,
                },
            )
            course.weight, course.timetable = weight, sections
            course.majors = (
                SOFTWARE
                if number in SOFTWARE_COURSES
                else HARDWARE
                if number in HARDWARE_COURSES
                else ALL
            )
            courses.append(course)
        return courses

    def make_sections(self, term, courses):
        sections = []
        for course in courses:
            for crn, number, days, start, end, room, cap, room_cap, teacher in course.timetable:
                capacity = cap or self.missing_capacity(course)
                if not room_cap or room_cap < capacity:
                    room_cap = self.missing_room(capacity)
                sections.append(
                    Section.objects.create(
                        term=term,
                        course=course,
                        crn=crn,
                        number=number,
                        days=days,
                        start_minute=start,
                        end_minute=end,
                        instructor=f"Demo Instructor {teacher}" if teacher else "Staff",
                        room=room,
                        capacity=capacity,
                        room_capacity=room_cap,
                    )
                )
        return sections

    def missing_capacity(self, course):
        if course.is_lab:
            return self.rng.choice([18, 20])
        if course.level >= 600:
            return self.rng.choice([10, 15, 20])
        return self.rng.choice([20, 30, 35, 40])

    def missing_room(self, capacity):
        # Lecture rooms are usually much larger than the section cap (median slack 20+).
        rooms = [(size, weight) for size, weight in ROOM_SIZES if size > capacity]
        return self.weighted(rooms)[0] if rooms else capacity + 2

    def make_students(self, sections, classes):
        rng = self.rng
        taken = set(Student.objects.values_list("pseudonym", flat=True))
        students = []
        while len(students) < STUDENTS:
            pseudonym = f"S-{rng.getrandbits(24):06x}demo"
            if pseudonym in taken:
                continue
            taken.add(pseudonym)
            class_code, class_level, _ = self.weighted(classes)
            major = self.weighted(MAJOR_MIX)[0]
            students.append(
                Student(
                    pseudonym=pseudonym, major=major, class_code=class_code, class_level=class_level
                )
            )
        Student.objects.bulk_create(students)
        students = list(Student.objects.filter(pseudonym__in=[s.pseudonym for s in students]))

        links = []
        for student in students:
            student.schedule = []
            options = [s for s in sections if self.fits(student, s.course)]
            rng.shuffle(options)
            if student.class_level >= 5:
                target = rng.randint(2, 3)
            else:
                target = self.weighted(SCHEDULE_SIZES)[0]
            for section in options:
                if len(student.schedule) == target:
                    break
                if any(s.course_id == section.course_id for s in student.schedule):
                    continue
                if any(section.overlaps(s) for s in student.schedule):
                    continue
                student.schedule.append(section)
            links += [
                Student.current_sections.through(student_id=student.pk, section_id=s.pk)
                for s in student.schedule
            ]
        Student.current_sections.through.objects.bulk_create(links)
        return students

    def make_requests(self, term, courses, sections, students, count):
        rng = self.rng
        others = count - round(count * CAPACITY_SHARE)
        kinds = [Request.ErrorType.CAPACITY] * (count - others)
        for kind, share in RESTRICTED_SHARES:
            kinds += [kind] * round(others * share)
        kinds += [Request.ErrorType.MAJOR] * (count - len(kinds))
        kinds.sort(key=lambda kind: kind == Request.ErrorType.CAPACITY)  # hardest to place first

        by_course = {}
        for section in sections:
            by_course.setdefault(section.course_id, []).append(section)
        # Only courses that received requests that term are requested; at least one per course.
        wanted = [c for c in courses if c.weight] or courses
        # How many requests each student sends follows the real spread (most send just one).
        quota, order = {}, rng.sample(students, len(students))
        for student in order:
            if sum(quota.values()) >= count:
                break
            quota[student.pk] = self.weighted(REQUESTS_PER_STUDENT)[0]
        used, requests = set(), []
        for kind in kinds:
            for attempt in range(500):
                senders = [s for s in order if quota.get(s.pk, 0) > 0]
                if attempt < 300 and senders:
                    student = rng.choices(senders, weights=[quota[s.pk] for s in senders])[0]
                else:  # every sender is used up or unsuitable: let anyone send one more
                    student = rng.choice(students)
                pool = [c for c in wanted if self.matches(kind, student, c)]
                if attempt >= 400:  # rare combinations: allow courses nobody asked for that term
                    pool = [c for c in courses if self.matches(kind, student, c)]
                if not pool:
                    continue
                course = rng.choices(pool, weights=[c.weight or 1 for c in pool])[0]
                enrolled = any(s.course_id == course.pk for s in student.schedule)
                if (student.pk, course.pk) not in used and not enrolled:
                    break
            else:
                raise CommandError("Not enough distinct student/course pairs; lower --requests.")
            used.add((student.pk, course.pk))
            quota[student.pk] = quota.get(student.pk, 1) - 1
            options = by_course[course.pk]
            # Students almost always name a CRN, usually one that fits their schedule.
            fitting = [s for s in options if not any(s.overlaps(o) for o in student.schedule)]
            requested = None if rng.random() < 0.03 else rng.choice(fitting or options)
            requests.append(
                Request(
                    term=term,
                    student=student,
                    course=course,
                    requested_section=requested,
                    error_type=kind,
                    # Prerequisite requests need a petition number; others almost never have one.
                    has_petition=rng.random() < (0.75 if kind == "prereq" else 0.01),
                    submitted_at=self.submitted_at(term.form_opens),
                )
            )
        Request.objects.bulk_create(requests)
        return requests

    def submitted_at(self, opens):
        rng = self.rng
        day = rng.choices(range(7), weights=DAY_WEIGHTS)[0]
        if day == 0:  # the rush right after the form opens
            minutes = min(int(rng.expovariate(1 / 150)), 12 * 60)
            return opens + timedelta(minutes=minutes, seconds=rng.randint(0, 59))
        hour = rng.choices(list(HOUR_WEIGHTS), weights=list(HOUR_WEIGHTS.values()))[0]
        moment = datetime.combine(
            opens.date() + timedelta(days=day), time(hour, rng.randint(0, 59), rng.randint(0, 59))
        )
        return moment.replace(tzinfo=opens.tzinfo)

    def make_users(self):
        ensure_roles()
        password = secrets.token_urlsafe(9)
        created_users = []
        for username, role in (("staff1", STAFF), ("admin1", ADMIN)):
            user, created = User.objects.get_or_create(username=username)
            if not created:
                continue
            created_users.append(f"{username} ({role})")
            user.is_staff = role == ADMIN  # admin1 manages courses and terms in the admin site
            user.set_password(password)
            user.save()
            user.groups.set([Group.objects.get(name=role)])
        return created_users, password

    def weighted(self, mix):
        return self.rng.choices(mix, weights=[row[-1] for row in mix])[0]

    @staticmethod
    def fits(student, course):
        """A course this student may normally take (right level and an allowed major)."""
        levels = LEVELS[student.class_code]
        if student.class_level >= 5 and course.cross_listed_as:
            levels = (*levels, course.level)  # graduate students take the 6xx cross-listing
        return course.level in levels and student.major in course.majors

    def matches(self, kind, student, course):
        """Courses that make each error type believable for this student."""
        if kind == Request.ErrorType.CAPACITY:
            return self.fits(student, course)
        if kind == Request.ErrorType.CLASS:  # an undergraduate asking for a later-year course
            return (
                student.class_level <= 4
                and course.level >= max(300, 100 * (student.class_level + 1))
                and student.major in course.majors
            )
        if kind == Request.ErrorType.PREREQ:  # the right stage, but a prerequisite is missing
            return course.level >= 300 and self.fits(student, course)
        # Major restriction: the right level, but the course is reserved for other majors.
        return student.major not in course.majors and course.level in LEVELS[student.class_code]
