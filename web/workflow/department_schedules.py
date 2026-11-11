"""Department Excel/CSV -> student IDs and CRNs -> same-semester RESIS meetings."""

import csv
import hashlib
import io
import re
from types import SimpleNamespace
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from core.imports import CLASSES
from core.models import Student, Term

from .schedule_models import DepartmentSchedule, ScheduleBatch
from .setup_models import StudentSubmission

MAX_BYTES = 20 * 1024 * 1024
MAX_ROWS = 100000
SCHEDULE_FIELDS = {"schedule_status", "current_schedule", "other_courses"}


def student_key(value):
    value = scalar(value)
    if not re.fullmatch(r"[0-9]{9}", value):
        raise ValidationError("Student ID must contain exactly 9 digits; preserve IDs as text.")
    return salted_hmac("capsis.department.student-id", value, algorithm="sha256").hexdigest()


def scalar(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def header(value):
    return re.sub(r"[^a-z0-9]", "", scalar(value).lower())


def course_identity(value):
    """Excel may turn numeric 062 / 0000 into 62 / 0; preserve department and suffix."""
    code = scalar(value).upper()
    match = re.fullmatch(r"([A-Z]+)\s+([0-9]+)([A-Z][A-Z0-9]*)?", code)
    if match:
        return match[1], str(int(match[2])), match[3] or ""
    return code


def read_rows(raw, name):
    if not raw or len(raw) > MAX_BYTES:
        raise ValidationError("Choose an Excel or CSV file up to 20 MB.")
    book = None
    try:
        if name.lower().endswith(".xlsx"):
            with ZipFile(io.BytesIO(raw)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 150 * 1024 * 1024:
                    raise ValidationError("The expanded Excel file is too large.")
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            for sheet in book:
                if sheet.max_row is None:
                    sheet.calculate_dimension(force=True)
            populated = [s for s in book if s.max_row and s.max_row > 1]
            if len(populated) != 1:
                raise ValidationError("Use one worksheet containing the registration table.")
            source = populated[0].iter_rows(values_only=True)
        elif name.lower().endswith(".csv"):
            source = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        else:
            raise ValidationError("Choose .xlsx or UTF-8 .csv.")
        names = [header(v) for v in next(source)]
        if len(names) != len(set(names)):
            raise ValidationError("Column headings must be unique.")
        aliases = {
            "term": "termcode",
            "termcodekey": "termcode",
            "studentid": "id",
            "crnkey": "crn",
            "crsenumber": "coursenumber",
            "class": "clascode",
            "major": "majrcode1",
            "registrationstatus": "registrationstatuscode",
        }
        names = [aliases.get(n, n) for n in names]
        if not {"termcode", "id", "crn"}.issubset(names) or len(names) != len(set(names)):
            raise ValidationError("Include TERM_CODE, ID (9-digit student ID), and CRN columns.")
        result = []
        for number, values in enumerate(source, 2):
            if number > MAX_ROWS + 1:
                raise ValidationError("Use no more than 100,000 registration rows.")
            if any(v is not None and scalar(v) for v in values):
                if len(values) != len(names):
                    raise ValidationError(
                        f"Row {number}: keep every column, including blank cells."
                    )
                result.append((number, dict(zip(names, values, strict=False))))
        if not result:
            raise ValidationError("The file has no student registrations.")
        return result
    except (
        BadZipFile,
        UnicodeError,
        StopIteration,
        OSError,
        ValueError,
        KeyError,
        csv.Error,
        ParseError,
        InvalidFileException,
    ) as exc:
        raise ValidationError("Could not read this registration file.") from exc
    finally:
        if book:
            book.close()


def preview(raw, name, term):
    rows = read_rows(raw, name)
    terms = sorted({scalar(r.get("termcode")) for _, r in rows})
    report = {
        "digest": hashlib.sha256(raw).hexdigest(),
        "source_name": name[:200],
        "rows": len(rows),
        "term_codes": terms,
        "students": 0,
        "registrations": 0,
        "duplicates": 0,
        "excluded": 0,
        "issues": [],
        "issue_count": 0,
        "records": [],
        "timing_reviews": [],
    }

    def issue(message):
        report["issue_count"] += 1
        if len(report["issues"]) < 200:
            report["issues"].append(message)

    if terms != [term.code]:
        issue(
            f"File semester: {', '.join(terms) or 'missing'}. "
            f"Selected: {term.code} ({term.name}). Semester must match; CRNs are reused."
        )
    latest = term.resis_snapshots.first()
    if not latest or not latest.applied:
        issue(f"Sync and apply the complete RESIS catalog for {term.name} ({term.code}) first.")
    report["snapshot_id"] = latest.pk if latest else None
    report["snapshot_digest"] = latest.digest if latest else ""
    catalog = (
        {s["crn"]: s for s in latest.courses}
        if latest and latest.applied and terms == [term.code]
        else {}
    )
    records, pairs, blanks = {}, set(), set()
    timing_reviews = {}
    for number, row in rows:
        try:
            key = student_key(row.get("id"))
        except ValidationError:
            issue(f"Row {number}: invalid 9-digit student ID.")
            continue
        status = scalar(row.get("registrationstatuscode")).upper()
        if status in {"DR", "DD", "DW", "W", "WW", "DROP", "DROPPED", "WITHDRAWN"}:
            report["excluded"] += 1
            continue
        if status and status not in {"RE", "RW", "REGISTERED", "ACTIVE"}:
            issue(f"Row {number}: registration status {status} needs review.")
            continue
        flags = [scalar(row.get(k)).upper() for k in ("registeredind", "enrolledind") if k in row]
        if flags and any(v not in {"Y", "N"} for v in flags):
            issue(f"Row {number}: check enrollment/registration indicators.")
            continue
        if "N" in flags:
            report["excluded"] += 1
            continue
        crn = scalar(row.get("crn"))
        profile = {
            "major": scalar(row.get("majrcode1", row.get("major"))),
            "class": scalar(row.get("clascode", row.get("class"))),
        }
        record = records.setdefault(key, {"key": key, "crns": [], "profile": profile})
        if record["profile"] != profile:
            issue(f"Row {number}: conflicting student major/class values.")
        if not crn:
            blanks.add(key)
            continue
        if not re.fullmatch(r"[0-9]{5}", crn):
            issue(f"Row {number}: use a 5-digit CRN.")
            continue
        if (key, crn) in pairs:
            report["duplicates"] += 1
            continue
        pairs.add((key, crn))
        record["crns"].append(crn)
        if not catalog:
            continue
        section = catalog.get(crn)
        if not section:
            issue(f"Row {number}: CRN {crn} is not in this semester's synced RESIS catalog.")
            continue
        if row.get("subjcode") and row.get("coursenumber"):
            code = f'{scalar(row["subjcode"])} {scalar(row["coursenumber"])}'.upper()
            if course_identity(code) != course_identity(section["course"]):
                issue(f"Row {number}: CRN {crn} course differs from RESIS ({section['course']}).")
        if row.get("sectionnumber") and scalar(row["sectionnumber"]).lstrip("0") != str(
            section["number"]
        ).lstrip("0"):
            issue(f"Row {number}: CRN {crn} section number differs from RESIS.")
        if not section["meetings"]:
            timing_reviews[crn] = {
                "crn": crn,
                "course": section["course"],
                "section": section["number"],
            }
        elif any(
            not m["days"] or m["start"] is None or m["end"] is None or m["end"] <= m["start"]
            for m in section["meetings"]
        ):
            issue(f"Row {number}: CRN {crn} has missing or unverified RESIS meeting times.")
    for key in blanks:
        if records[key]["crns"]:
            issue("A student has both a no-registration row and registered CRNs.")
    report.update(students=len(records), registrations=len(pairs), records=list(records.values()))
    report["timing_reviews"] = [timing_reviews[k] for k in sorted(timing_reviews)]
    return report


@transaction.atomic
def apply(report, term, actor, captured_at, no_fixed_crns=None):
    term = Term.objects.select_for_update().get(pk=term.pk)
    if term.workflow.forms_open or term.plans.exists():
        raise ValidationError(
            "Close requests before uploading schedules, and import before generating a solution."
        )
    if not captured_at or timezone.is_naive(captured_at) or captured_at > timezone.now():
        raise ValidationError(
            "Enter when this schedule export was captured; it cannot be in the future."
        )
    latest = term.resis_snapshots.first()
    if (
        report["issue_count"]
        or not latest
        or not latest.applied
        or latest.pk != report["snapshot_id"]
        or latest.digest != report["snapshot_digest"]
        or report["term_codes"] != [term.code]
    ):
        raise ValidationError(
            "Resolve the preview issues and validate again against the latest RESIS sync."
        )
    expected = {r["crn"] for r in report.get("timing_reviews", [])}
    confirmed = set(no_fixed_crns or [])
    if confirmed != expected:
        raise ValidationError(
            "Confirm which listed courses have no fixed meeting time, "
            "or correct RESIS and validate again."
        )
    batch, created = ScheduleBatch.objects.get_or_create(
        term=term,
        digest=report["digest"],
        snapshot=latest,
        defaults={
            "uploaded_by": actor,
            "captured_at": captured_at,
            "source_name": report["source_name"],
            "stats": {
                **{k: v for k, v in report.items() if k not in {"records", "issues"}},
                "no_fixed_crns": sorted(confirmed),
            },
        },
    )
    if not created:
        current_keys = set(batch.schedules.values_list("student_key", flat=True))
        if any(row["key"] not in current_keys for row in report["records"]):
            raise ValidationError(
                "This earlier import has been replaced. Validate the latest department export."
            )
        return batch, False
    links = {}
    for submission in StudentSubmission.objects.filter(request__term=term).select_related(
        "request"
    ):
        for answer in submission.answers:
            if answer["id"] == "student_id":
                try:
                    key = student_key(answer["value"])
                    links.setdefault(key, set()).add(submission.request.student_id)
                except ValidationError:
                    pass
    for record in report["records"]:
        matches = links.get(record["key"], set())
        if len(matches) > 1:
            raise ValidationError(
                "A student ID links to multiple CAP-SIS students. Review identity before importing."
            )
        current = DepartmentSchedule.objects.filter(term=term, student_key=record["key"]).first()
        bound = next(iter(matches), current.student_id if current else None)
        if (
            bound
            and DepartmentSchedule.objects.filter(term=term, student_id=bound)
            .exclude(student_key=record["key"])
            .exists()
        ):
            raise ValidationError(
                "Multiple student IDs map to the same student. Review identity before importing."
            )
        if current and current.student_id and bound and current.student_id != bound:
            raise ValidationError("A student ID has a conflicting saved identity.")
        saved, _ = DepartmentSchedule.objects.update_or_create(
            term=term,
            student_key=record["key"],
            defaults={
                "batch": batch,
                "student_id": bound,
                "crns": sorted(record["crns"]),
                "profile": record["profile"],
            },
        )
        bind_core(saved)
    from .services import record as audit

    audit(
        actor,
        term,
        "department_schedules_imported",
        batch=batch.pk,
        students=report["students"],
        no_fixed_crns=sorted(confirmed),
    )
    return batch, True


def resolved_sections(schedule, catalog=None, core=None):
    if catalog is None:
        catalog = {s["crn"]: s for s in schedule.batch.snapshot.courses}
    if core is None:
        core = {s.crn: s for s in schedule.term.sections.select_related("course")}
    result = []
    for crn in schedule.crns:
        source = catalog[crn]
        local = core.get(crn)
        result.append(
            SimpleNamespace(
                pk=local.pk if local else f"resis:{crn}",
                crn=crn,
                no_fixed_time=crn in schedule.batch.stats.get("no_fixed_crns", []),
                number=source["number"],
                course=SimpleNamespace(code=source["course"]),
                course_id=local.course_id if local else None,
                meetings=SimpleNamespace(
                    all=lambda source=source: [
                        SimpleNamespace(
                            days=m["days"],
                            start_minute=m["start"],
                            end_minute=m["end"],
                            time_label=(
                                f'{m["start"] // 60:02d}:{m["start"] % 60:02d}–'
                                f'{m["end"] // 60:02d}:{m["end"] % 60:02d}'
                            ),
                        )
                        for m in source["meetings"]
                    ]
                ),
            )
        )
    return result


def bind_core(schedule):
    if schedule.student_id:
        student = schedule.student
        student.current_sections.remove(*student.current_sections.filter(term=schedule.term))
        student.current_sections.add(*schedule.term.sections.filter(crn__in=schedule.crns))


def resolved_for_term(term):
    # Prefetch shares each large RESIS JSON catalog between student rows.
    rows = term.department_schedules.filter(student__isnull=False).prefetch_related(
        "batch__snapshot"
    )
    core = {s.crn: s for s in term.sections.select_related("course")}
    catalogs, result = {}, {}
    for row in rows:
        snapshot = row.batch.snapshot
        if snapshot.pk not in catalogs:
            catalogs[snapshot.pk] = {s["crn"]: s for s in snapshot.courses}
        result[row.student_id] = resolved_sections(row, catalogs[snapshot.pk], core)
    return result


def student_sections(student, term, cache=None):
    if cache is not None:
        if student.pk in cache:
            return cache[student.pk]
        return list(student.current_sections.filter(term=term).prefetch_related("meetings"))
    schedule = (
        DepartmentSchedule.objects.filter(term=term, student=student)
        .select_related("batch__snapshot")
        .first()
    )
    if schedule:
        return resolved_sections(schedule)
    return list(student.current_sections.filter(term=term).prefetch_related("meetings"))


def readiness(term):
    latest = term.resis_snapshots.first()
    rows = term.department_schedules.select_related("batch").all()
    present = bool(latest and latest.applied and rows.exists())
    stale = present and rows.exclude(batch__snapshot=latest).exists()
    missing = term.requests.exclude(student__department_schedules__term=term).exists()
    return present and not stale and not missing, (
        "Upload department schedules after requests close, using this semester's RESIS catalog."
        if not present
        else "RESIS changed. Validate and import the schedule file again."
        if stale
        else "Some requesting students have no department schedule."
        if missing
        else f"{rows.count()} student schedules matched to RESIS."
    )


def identity_for(copy, term, existing_student=None, answers=None):
    """Join a Google-backed request to department registration data by student ID."""
    if answers is None:
        answers = copy.payload.get("answers", {})
    key = student_key(answers.get("student_id"))
    schedule = DepartmentSchedule.objects.filter(term=term, student_key=key).first()
    if not schedule:
        return None
    if existing_student:
        if (
            DepartmentSchedule.objects.filter(term=term, student=existing_student)
            .exclude(pk=schedule.pk)
            .exists()
        ):
            raise ValidationError(
                "A different student ID is already linked to this account. Review identity."
            )
        if schedule.student_id and schedule.student_id != existing_student.pk:
            raise ValidationError(
                "Student ID and verified account map to different students. Review identity."
            )
        schedule.student = existing_student
        schedule.save(update_fields=["student"])
    student = schedule.student
    if not student:
        # The student's own answers come first, as in the training data. The registrar's codes
        # are only a fallback: ECMP covers both CCE and CSE, and a file exported when the form
        # closes may show the current year rather than the year of the requested semester.
        def standing(value):
            return CLASSES.get(str(value or "").strip().upper())

        klass, level = (
            standing(answers.get("year_level"))
            or standing(schedule.profile.get("class"))
            or ("", 0)
        )
        majors = {"ECMP": "CCE", "EECE": "ECE", "CCE": "CCE", "ECE": "ECE", "CSE": "CSE"}
        major = majors.get(answers.get("major") or "") or majors.get(
            schedule.profile.get("major") or ""
        )
        if not klass or not major:
            raise ValidationError(
                "Review the student's major and class standing in the department file."
            )
        student, _ = Student.objects.get_or_create(
            pseudonym="S-" + key[:16],
            defaults={"major": major, "class_code": klass, "class_level": level},
        )
        schedule.student = student
        schedule.save(update_fields=["student"])
    bind_core(schedule)
    return SimpleNamespace(access=SimpleNamespace(student=student, user=None))
