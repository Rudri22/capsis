"""Explicit, term-scoped shared courses; registration codes and quotas stay intact."""
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd

CONFIG = Path(__file__).resolve().with_name('course_groups.json')
GROUPED_COLUMNS = ('sections_of_course', 'course_total_requests_per_seat', 'course_unmet_room')


def definitions():
    return json.loads(CONFIG.read_text(encoding='utf-8'))['groups']


def config_digest():
    return hashlib.sha256(CONFIG.read_bytes()).hexdigest()


def groups(term):
    return [g for g in definitions() if g['term_code'] == str(term).removesuffix('.0')]


def course_key(term, course):
    return next((g['course'] for g in groups(term) if course in g['codes']), course)


def section_key(term, crn):
    for group in groups(term):
        for number, members in group['sections'].items():
            if str(crn) in members:
                return group['course'] + '::' + number
    return str(crn)


def equivalent_crns(term, crn):
    for group in groups(term):
        for members in group['sections'].values():
            if str(crn) in members:
                return set(members)
    return {str(crn)}


def archived_sections(root):
    with zipfile.ZipFile(Path(root)/'last_final_data/other data/resis source tables.zip') as archive:
        return pd.read_csv(io.BytesIO(archive.read('sections.csv')), dtype=str, keep_default_na=False)


def merge_course_features(table, requests, sections):
    """Pool only three course-level inputs, preserving all code-specific fields.

    The existing approved unmet-room input already uses shared physical rooms.
    Recover that same room space from own-code demand minus unmet-room, then
    replace only the demand numerator with the combined course request count.
    Every own-code ratio is checked against full source requests and published
    limits before this algebra is allowed. No labels or outcomes are consulted.
    """
    result = table.copy()
    reports = []
    for group in definitions():
        term, codes = group['term_code'], group['codes']
        affected = table.term_code.astype(str).str.removesuffix('.0').eq(term) & table.course.isin(codes)
        if not affected.any():
            continue
        inventory = sections[sections.term_code.astype(str).eq(term) & sections.course.isin(codes)]
        configured = {c for pair in group['sections'].values() for c in pair}
        if set(inventory.crn.astype(str)) != configured or inventory.crn.duplicated().any():
            raise ValueError('Shared course inventory differs from the confirmed section pairs')
        capacities = pd.to_numeric(inventory.public_limit, errors='coerce')
        if not capacities.gt(0).all():
            raise ValueError('Shared course needs known positive code-specific published limits')
        full = requests[requests.term_code.astype(str).str.removesuffix('.0').eq(term) & requests.course.isin(codes)]
        if full.request_id.duplicated().any():
            raise ValueError('Duplicate source request in shared course demand')
        code_requests = full.groupby('course').size().to_dict()
        code_seats = capacities.groupby(inventory.course).sum().to_dict()
        combined = len(full)
        shared_limit = float(capacities.sum())
        reconstructed_rooms = []
        for rid, row in table.loc[affected].iterrows():
            count, seats = code_requests.get(row.course, 0), code_seats[row.course]
            if not np.isclose(float(row.course_total_requests_per_seat), count/seats, rtol=1e-8, atol=1e-9):
                raise ValueError('Approved own-code demand does not match source requests and published limits')
            old_unmet = float(row.course_unmet_room)
            if np.isfinite(old_unmet):
                reconstructed_rooms.append(count-old_unmet)
            result.at[rid, 'sections_of_course'] = len(group['sections'])
            result.at[rid, 'course_total_requests_per_seat'] = combined/shared_limit
            result.at[rid, 'course_unmet_room'] = old_unmet + combined-count
        if reconstructed_rooms and not np.allclose(reconstructed_rooms, reconstructed_rooms[0]):
            raise ValueError('Code-specific inputs disagree about the shared course room population')
        reports.append(dict(term_code=term, course=group['course'], selected_requests=int(affected.sum()),
            all_source_requests=combined, physical_sections=len(group['sections']), registration_crns=len(configured),
            combined_published_seats=shared_limit, shared_room_space=reconstructed_rooms[0] if reconstructed_rooms else None))
    return result, reports


def group_allocator_resources(term, resources, room_inventory):
    """Balance two physical sections once, retaining every original seat constraint."""
    resources = dict(resources)
    section_courses = {}
    for group in groups(term):
        for number, members in group['sections'].items():
            section_keys = ['section:'+crn for crn in members]
            present = [key for key in section_keys if key in resources]
            if not present:
                continue
            if len(present) != len(section_keys):
                raise ValueError('Shared section has incomplete code-specific resource evidence')
            shared = [key for key, room in room_inventory.items()
                      if set(room['members']) == set(members) and key in resources]
            if not shared:
                raise ValueError('Confirmed shared section lacks a shared physical-room resource')
            # Repeated M/W/F constraints describe the same physical class. One
            # bottleneck resource carries its balance objective; every constraint stays.
            key = min(shared, key=lambda k: (room_inventory[k]['physical_capacity'], k))
            room = room_inventory[key]
            resources[key] = replace(resources[key], balance_group=group['course'],
                                     occupied=room['protected_background'], capacity=room['physical_capacity'])
            for section in section_keys:
                section_courses[section] = group['course']
                resources[section] = replace(resources[section], balance_group=None)
    return resources, section_courses
