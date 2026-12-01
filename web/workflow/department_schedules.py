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

from core.models import Student, Term

from .schedule_models import DepartmentSchedule, ScheduleBatch
from .setup_models import StudentSubmission

MAX_BYTES = 20 * 1024 * 1024
MAX_ROWS = 100000
SCHEDULE_FIELDS = {"schedule_status", "current_schedule", "other_courses"}

# Verified bytes for the Fall rehearsal workbook and its three correction files.
# Keep recognition stable when resetting the local semester's audit history.
FALL_WALKTHROUGH_SCHEDULE_DIGESTS = frozenset(
    {
        "5b46fa21d6eb597c5bb0e84882dbbcd27c8aed0acdb1911f7bba24543d899014",
        "113ea9f8a72a20fd8529407646c3b58f1573ac7285b8f39147c73d612122e524",
        "c13716fa808fe906f3d8ba0a4ce5e0cfdacb7dd2cd52b96860f5768e9d306c52",
        "9b8cc1fcdf69374493748cb3983b752528d4a3241dd0a8e2c2de5e78d329e4cc",
    }
)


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
        department = scalar(row.get("deptcode"))
        if not crn:
            if department:
                record.setdefault("department_codes", {}).setdefault(crn, department)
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
        if department:
            record.setdefault("department_codes", {})[crn] = department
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
        if section.get("meetings_need_review"):
            issue(
                f"Row {number}: Verify the RESIS meeting schedule for CRN {crn} before importing."
            )
        elif not section["meetings"] or section.get("has_time_without_days"):
            timing_reviews[crn] = {
                "crn": crn,
                "course": section["course"],
                "section": section["number"],
                **({"has_time_without_days": True} if section.get("has_time_without_days") else {}),
            }
        if any(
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
    if term.workflow.automate_intake:
        from .intake_lifecycle import collection_state

        if collection_state(term)["stage"] not in (
            "schedules",
            "responses",
            "ready",
            "empty",
            "schedule_excel",
        ):
            raise ValidationError(
                "Wait for the request form to close and responses to sync "
                "before importing schedules."
            )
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
    reconstructed = report["digest"] in reconstruction_digests(term)
    if not reconstructed:
        links = request_schedule_links(term)
        for key, student in eligible_replay_schedule_links(term, captured_at).items():
            links.setdefault(key, set()).add(student)
    for record in report["records"]:
        matches = links.get(record["key"], set())
        if len(matches) > 1:
            raise ValidationError(
                "A student ID links to multiple CAP-SIS students. Review identity before importing."
            )
        current = DepartmentSchedule.objects.filter(term=term, student_key=record["key"]).first()
        if reconstructed and current and current.student_id:
            raise ValidationError("A reconstructed schedule cannot replace a verified timetable.")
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
                "profile": {
                    **record["profile"],
                    **(
                        {"department_codes": record["department_codes"]}
                        if record.get("department_codes")
                        else {}
                    ),
                },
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
                no_fixed_time=(
                    not source["meetings"] and crn in schedule.batch.stats.get("no_fixed_crns", [])
                ),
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


def review_schedule(student, term):
    """Resolve the same schedule for timetable review and section validation."""
    requires_schedules = hasattr(term, "setup") and term.setup.form_schema.get(
        "department_schedules"
    )
    linked_schedule = False
    reconstructed = None
    if requires_schedules:
        saved = (
            term.department_schedules.filter(student=student)
            .select_related("batch__snapshot")
            .first()
        )
        linked_schedule = bool(saved and catalog_matches([saved], term.resis_snapshots.first()))
        if not linked_schedule:
            reconstructed = reconstructed_schedules(term).get(student.pseudonym)
        current = (
            resolved_sections(saved if linked_schedule else reconstructed)
            if (linked_schedule or reconstructed)
            else []
        )
    else:
        current = student_sections(student, term)
    missing_schedule = bool(requires_schedules and not (linked_schedule or reconstructed))
    return current, linked_schedule, reconstructed, missing_schedule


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


def request_schedule_links(term):
    links = {}
    submissions = StudentSubmission.objects.filter(request__term=term).values_list(
        "request__student_id", "answers"
    )
    for student_id, answers in submissions:
        for answer in answers:
            if answer["id"] == "student_id":
                try:
                    links.setdefault(student_key(answer["value"]), set()).add(student_id)
                except ValidationError:
                    continue
    return links


def schedule_match_preview(term, report):
    """Count only matches by verified ID or a saved, current-snapshot link."""
    incoming = {record["key"] for record in report["records"]}
    requesting = set(term.requests.values_list("student_id", flat=True))
    if report["digest"] in reconstruction_digests(term):
        keys = replay_identity_keys(term)
        matched = sum(key in incoming for key in keys.values())
        return {
            "matched": matched,
            "unmatched": len(requesting) - matched,
            "reconstructed": True,
        }
    saved = dict(
        term.department_schedules.filter(batch__snapshot_id=report["snapshot_id"]).values_list(
            "student_key", "student_id"
        )
    )
    links = request_schedule_links(term)
    matched = {student for student in saved.values() if student in requesting}
    for key in incoming:
        students = links.get(key, set())
        if len(students) == 1 and (saved.get(key) is None or saved[key] in students):
            matched.update(students)

    # Google copies can be waiting to become requests until the ID can be matched.
    pending = set()
    connection = getattr(term, "google_intake", None)
    if connection:
        answers = connection.copies.filter(
            state="copied", request__isnull=True, email_verified=True
        ).values_list("payload__answers", flat=True)
        for answer in answers:
            if isinstance(answer, dict):
                try:
                    key = student_key(answer.get("student_id"))
                except ValidationError:
                    continue
                if key not in links and saved.get(key) not in requesting:
                    pending.add(key)
    known_matches = len(matched) + len(pending & (incoming | saved.keys()))
    return {"matched": known_matches, "unmatched": len(requesting) + len(pending) - known_matches}


def unmatched_requests(term):
    return term.requests.exclude(student__department_schedules__term=term)


def replay_identity_keys(term):
    from .models import Audit

    match = Audit.objects.filter(term=term, action="historical_replay_identity_match").first()
    return match.data["schedule_keys"] if match else {}


def reconstruction_digests(term):
    """Fingerprints of registration files recorded as reconstructed demo inputs."""
    from .demo_tree import available

    digests = set(
        term.audit_set.filter(action="historical_demo_registrations").values_list(
            "data__sha256", flat=True
        )
    )
    if available(term) and replay_identity_keys(term):
        digests.update(FALL_WALKTHROUGH_SCHEDULE_DIGESTS)
    return digests


def reconstructed_schedules(term):
    """Resolve trusted demo IDs separately from verified schedule bindings."""
    digests = reconstruction_digests(term)
    if not digests:
        return {}
    by_key = {key: pseudonym for pseudonym, key in replay_identity_keys(term).items()}
    rows = list(
        term.department_schedules.filter(
            batch__digest__in=digests, student_key__in=by_key
        ).prefetch_related("batch__snapshot")
    )
    if rows and catalog_matches(rows, term.resis_snapshots.first()):
        return {by_key[row.student_key]: row for row in rows}
    return {}


def eligible_replay_schedule_links(term, captured_at):
    keys = replay_identity_keys(term)
    if not keys:
        return {}
    archive = term.requests.filter(student__pseudonym__in=keys)
    earliest = (
        archive.filter(submitted_at__isnull=False)
        .order_by("submitted_at")
        .values_list("submitted_at", flat=True)
        .first()
    )
    if earliest is None or captured_at > earliest:
        return {}
    return {
        keys[pseudonym]: student_id
        for pseudonym, student_id in archive.values_list("student__pseudonym", "student_id")
        .order_by()
        .distinct()
    }


def replay_identity_coverage(term):
    """Compare recovered archive identities with this term's uploaded registrations."""
    keys = replay_identity_keys(term)
    if not keys:
        return {}, 0
    uploaded = set(
        term.department_schedules.filter(student_key__in=keys.values()).values_list(
            "student_key", flat=True
        )
    )
    coverage = {pseudonym: key in uploaded for pseudonym, key in keys.items()}
    return coverage, sum(coverage.values())


def catalog_matches(rows, latest):
    """Only changes affecting saved registrations require a new review."""
    if not latest or not latest.applied:
        return False

    def timetable_signature(section):
        times = sorted((m["days"], m["start"], m["end"]) for m in section["meetings"])
        return (
            section["course"],
            section["number"],
            times,
            bool(section.get("has_time_without_days")),
            bool(section.get("meetings_need_review")),
        )

    crns_by_snapshot = {}
    snapshots = {}
    for row in rows:
        if row.batch.snapshot_id != latest.pk:
            snapshots[row.batch.snapshot_id] = row.batch.snapshot
            crns_by_snapshot.setdefault(row.batch.snapshot_id, set()).update(row.crns)
    if not snapshots:
        return True
    current = {section["crn"]: timetable_signature(section) for section in latest.courses}
    for snapshot_id, snapshot in snapshots.items():
        previous = {
            section["crn"]: timetable_signature(section)
            for section in snapshot.courses
            if section["crn"] in crns_by_snapshot[snapshot_id]
        }
        if any(
            crn not in current or current[crn] != previous.get(crn)
            for crn in crns_by_snapshot[snapshot_id]
        ):
            return False
    return True


def readiness(term):
    latest = term.resis_snapshots.first()
    rows = term.department_schedules.all()
    present = bool(latest and latest.applied and rows.exists())
    earlier = rows.exclude(batch__snapshot=latest).prefetch_related("batch__snapshot")
    stale = present and not catalog_matches(earlier, latest)
    missing = unmatched_requests(term).exists()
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
    schedule = (
        DepartmentSchedule.objects.filter(term=term, student_key=key)
        .select_related("batch")
        .first()
    )
    if not schedule or schedule.batch.digest in reconstruction_digests(term):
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
        levels = {
            "E1": ("E1", 1),
            "E2": ("E2", 2),
            "E3": ("E3", 3),
            "E4": ("E4", 4),
            "SO": ("E1", 1),
            "JR": ("E2", 2),
            "SR": ("E3", 3),
            "S4": ("E4", 4),
            "GR": ("GR", 5),
            "PH": ("PhD", 6),
        }
        klass, level = levels.get(
            schedule.profile.get("class") or answers.get("year_level", ""), ("", 0)
        )
        major = {
            "ECMP": "CCE",
            "EECE": "ECE",
            "CCE": "CCE",
            "ECE": "ECE",
            "CSE": "CSE",
            "CSEN": "CSE",
            "ECMP/CSEN": "CSE",
        }.get(schedule.profile.get("major") or answers.get("major", ""))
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
