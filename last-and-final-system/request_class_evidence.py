"""Recover class level only from an unambiguous same-term student form."""

def resolve_class_level(row, requests):
    direct = str(row.get('class_code', '') or '').strip()
    if direct in {'E1','E2','E3','E4'}:
        return direct, 'request_record'
    if direct in {'GR','PhD','PHD'}:
        return 'graduate', 'request_record'
    if direct or str(row.get('staff_added', '')).lower() != 'true':
        return None, 'unknown'
    same = requests[(requests['term_code'].astype(str) == str(row['term_code'])) &
                    (requests['student'].astype(str) == str(row['student'])) &
                    (requests['staff_added'].astype(str).str.lower() != 'true')]
    levels = set(same['class_code'].astype(str)) & {'E1','E2','E3','E4'}
    if len(levels) == 1:
        return next(iter(levels)), 'same_student_same_term_form'
    return None, 'unknown'

