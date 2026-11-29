"""Identify user-confirmed smaller-group labs for provisional scenario runs."""
import csv
from pathlib import Path


def load_confirmed_groups(path=None):
    path = Path(path) if path else Path(__file__).with_name('confirmed_grouped_labs.csv')
    with path.open(newline='', encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    required = {'term_code', 'course', 'meeting_type', 'evidence'}
    if any(set(row) != required or row['evidence'] != 'user confirmed smaller groups' for row in rows):
        raise ValueError('Invalid smaller-group lab evidence')
    return {(row['term_code'], row['course'], row['meeting_type'].lower()) for row in rows}


def is_confirmed_group_lab(term, course, meeting_type, confirmed):
    return (str(term), str(course), str(meeting_type).lower()) in confirmed

