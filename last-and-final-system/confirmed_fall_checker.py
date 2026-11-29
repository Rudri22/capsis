"""Term-aware PR #53 feasibility checker with the user-confirmed Fall timetable."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pandas as pd

from capsis_model.feasibility.tables import Checker
from capsis_model.feasibility.types import Meeting, Section


class ConfirmedFallChecker(Checker):
    confirmed_fall_timetable = True

    def __init__(self, tables, config=None, *, timetable_dir, historical_dir=None, **kwargs):
        super().__init__(tables, config=config, **kwargs)
        root = Path(timetable_dir)
        self.fall_enrollments = pd.read_csv(root/'fall_user_request_time_enrollments.csv', dtype=str)
        self.fall_meetings = pd.read_csv(root/'fall_user_request_time_meetings.csv', dtype=str)
        policy = pd.read_csv(Path(__file__).with_name('fall_no_fixed_meetings.csv'), dtype=str, keep_default_na=False)
        self.confirmed_no_fixed = {(r.term_code, r.course, r.crn) for r in policy.itertuples()
                                   if r.meeting_mode == 'online_no_fixed_meeting' and r.evidence == 'user_confirmed'}
        if set(self.fall_enrollments.term_code) != {'202710'} or set(self.fall_meetings.term_code) != {'202710'}:
            raise ValueError('Fall timetable has another semester')
        if self.fall_enrollments.duplicated(['student','crn']).any():
            raise ValueError('Duplicate Fall student/section rows')
        strict_file = root/'fall_strict_option_clashes.csv'
        self.strict_fall_clashes = None
        if strict_file.exists():
            strict = pd.read_csv(strict_file,dtype={'request_id':str,'option_id':str})
            if strict.duplicated(['request_id','option_id']).any():
                raise ValueError('Conflicting Fall clash checks')
            self.strict_fall_clashes = strict.set_index(['request_id','option_id'])['clash_minutes']
        self.robust_fall_no_overlap = set()
        self.robust_fall_known_overlap = set()
        robust_file = root/'fall_robust_clash_diagnostic.csv'
        manifest_file = root/'fall_robust_clash_manifest.json'
        if robust_file.exists() and manifest_file.exists():
            manifest = json.loads(manifest_file.read_text(encoding='utf8'))
            required = {'sources/clean/requests.csv', 'sources/clean/meetings.csv', 'sources/resis/meetings.csv',
                        'last_final/fall_user_request_time_enrollments.csv', 'last_final/fall_user_request_time_meetings.csv',
                        'last_final/fall_strict_option_clashes.csv', 'last_final/fall_confirmed_no_fixed_meetings.csv', 'features/fall_option_frame.pkl',
                        'last_final/fall_robust_clash_diagnostic.csv'}
            if set(manifest) != required:
                raise ValueError('Incomplete robust clash evidence manifest')
            private_root = root.parent
            for name, expected in manifest.items():
                path = (private_root/name).resolve()
                if not path.is_relative_to(private_root.resolve()) or not path.is_file():
                    raise ValueError('Invalid robust clash evidence source')
                if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                    raise ValueError('Robust clash evidence is stale; regenerate the diagnostic')
            robust = pd.read_csv(robust_file,dtype={'request_id':str,'option_id':str})
            if robust.duplicated(['request_id','option_id']).any():
                raise ValueError('Conflicting robust clash evidence')
            no_overlap = robust[robust.diagnostic_status.eq('proven_no_overlap_all_observed_versions')]
            self.robust_fall_no_overlap = set(zip(no_overlap.request_id,no_overlap.option_id))
            known_overlap = robust[robust.diagnostic_status.eq('proven_overlap_all_observed_candidate_versions')]
            self.robust_fall_known_overlap = set(zip(known_overlap.request_id,known_overlap.option_id))
        self.historical_schedules = self.historical_meetings = None
        if historical_dir is not None:
            root = Path(historical_dir)
            self.historical_schedules = pd.read_csv(root/'schedules_without_granted_sections.csv', dtype=str)
            self.historical_meetings = pd.read_csv(root/'meetings_without_granted_sections.csv', dtype=str)

    def _student(self, row, term):
        student = super()._student(row, term)
        if int(row['term_code']) != 202710:
            if self.historical_schedules is None:
                return student
            term_code = str(int(row['term_code']))
            rows = self.historical_schedules[
                self.historical_schedules.term_code.eq(term_code) &
                self.historical_schedules.student.eq(student.id)]
            if rows.empty:
                return replace(student, registrations=(), registrations_source='unknown')
            registrations = []
            for rec in rows.itertuples():
                raw = self.historical_meetings[
                    self.historical_meetings.term_code.eq(term_code) &
                    self.historical_meetings.student.eq(student.id) &
                    self.historical_meetings.crn.eq(rec.crn)]
                slots = []
                for meeting in raw.itertuples():
                    try:
                        start, end = int(float(meeting.start_minute)), int(float(meeting.end_minute))
                    except (TypeError, ValueError):
                        start, end = None, None
                    slots.append(Meeting(days=meeting.days if pd.notna(meeting.days) else '', start=start, end=end))
                section = term.sections.get(rec.crn) or Section(crn=rec.crn, course=rec.course)
                registrations.append(replace(section, meetings=tuple(slots)))
            return replace(student, registrations=tuple(registrations),
                           registrations_source='partial_reconstruction_from_final')
        rows = self.fall_enrollments[self.fall_enrollments.student.eq(student.id)]
        if rows.empty:
            return replace(student, registrations=(), registrations_source='unknown')
        registrations = []
        for rec in rows.itertuples():
            meetings = self.fall_meetings[self.fall_meetings.student.eq(student.id) &
                                          self.fall_meetings.crn.eq(rec.crn)]
            slots = tuple(Meeting(days=m.days, start=int(m.start_minute), end=int(m.end_minute))
                          for m in meetings.itertuples())
            section = term.sections.get(rec.crn) or Section(crn=rec.crn, course=rec.course)
            registrations.append(replace(section, meetings=slots))
        return replace(student, registrations=tuple(registrations), registrations_source='request_time')

    def option(self, request, term, option_id):
        """Represent a possible move within the same course as a section switch.

        The returned option is advisory; it does not drop or register a student.
        Multiple existing same-course registrations remain unresolved.
        """
        option = super().option(request, term, option_id)
        if request.student.registrations_source != 'request_time' or option.section.crn is None:
            return option
        held = [s for s in request.student.registrations if s.codes & request.codes]
        if len(held) == 1 and held[0].crn and held[0].crn != option.section.crn:
            return replace(option, replaces=held[0].crn)
        return option

    def check(self, request_id, option_id, *, stop_on_fail=False):
        results = super().check(request_id, option_id, stop_on_fail=stop_on_fail)
        # A supplied timetable shows listed registrations; absence of a course is
        # not proof of a complete record unless completeness is verified separately.
        if int(self._requests[str(request_id)]['term_code']) == 202710:
            results = [replace(r, status='WARN', detail='Registration-list completeness is not verified',
                               missing=('complete request-time registration list',))
                       if r.rule == 'R2' and r.status == 'PASS' else r for r in results]
            checked = None
            if self.strict_fall_clashes is not None:
                checked = self.strict_fall_clashes.get((str(request_id),str(option_id)))
            results = [replace(r, status='WARN', violated=False,
                               detail='Timetable completeness or meeting consistency requires review',
                               missing=('verified meeting times',))
                       if r.rule == 'R5' and (
                           (r.status == 'PASS' and (checked is None or pd.isna(checked) or float(checked) != 0))
                           or (r.violated and self.strict_fall_clashes is not None and
                               (checked is None or pd.isna(checked) or float(checked) == 0)))
                       else r for r in results]
            # The PR #53 checker does not understand user-confirmed no-fixed-time
            # meetings. Trust a separately computed zero only for its exact
            # missing-meeting warning and an exact term/course/CRN policy match.
            if checked is not None and pd.notna(checked) and float(checked) == 0:
                def known_no_fixed_warning(rule):
                    if rule.rule != 'R5' or rule.status != 'WARN' or rule.violated:
                        return False
                    return any(str(rule.detail) == f'Meeting times unknown for {course} ({crn})'
                               for term, course, crn in self.confirmed_no_fixed if term == '202710')
                results = [replace(r, status='PASS', detail='No observed overlap; confirmed course has no fixed meeting', missing=())
                           if known_no_fixed_warning(r) else r for r in results]
            if (str(request_id),str(option_id)) in self.robust_fall_no_overlap:
                results = [replace(r, status='PASS',
                                   detail='No observed overlap across available timetable versions', missing=())
                           if r.rule == 'R5' and r.status == 'WARN' and not r.violated
                           else r for r in results]
            if (str(request_id),str(option_id)) in self.robust_fall_known_overlap:
                results = [replace(r, status='WARN', violated=True,
                                   detail='Observed conflict across available candidate timetable versions', missing=())
                           if r.rule == 'R5' else r for r in results]
        elif self.historical_schedules is not None:
            results = [replace(r, status='WARN', violated=False,
                               detail='Historical timetable is reconstructed; '+r.detail,
                               missing=('verified request-time timetable',))
                       if r.rule == 'R5' and r.status in ('PASS','WARN') else r for r in results]
        return results

