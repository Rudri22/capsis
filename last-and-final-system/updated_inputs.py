"""Recalculate clash comparisons after non-allocating, pinned PR #53 checks.

The existing 34-column schema has clash-free counts, not a count of sections
with fully verified eligibility. A warning never establishes a pass. These
counts describe options without a hard failure and with known clash evidence;
other rule warnings remain attached to every option in the local audit.
"""
from dataclasses import asdict
import numpy as np
import pandas as pd

UPDATED_COLUMNS = ('n_clash_free_options', 'asked_n_clash_free_alternatives',
                   'asked_clash_minutes')


def recalculate(table, options, checks, requested):
    if not table.index.is_unique or options.duplicated(['request_id','option_id']).any():
        raise ValueError('Duplicate request or candidate')
    pairs = set(zip(options.request_id, options.option_id))
    if pairs != set(checks):
        raise ValueError('Every candidate needs exactly one preliminary check')
    result = table.copy()
    for rid in table.index:
        candidates = options[options.request_id.eq(rid)]
        if candidates.empty:
            raise ValueError('A selected request has no enumerated candidate sections')
        states = {}
        for row in candidates.itertuples():
            rules = checks[(rid, row.option_id)]
            if any(r.status == 'FAIL' for r in rules):
                states[row.option_id] = 0.0
                continue
            clash = next((r for r in rules if r.rule == 'R5'), None)
            if clash is not None and clash.status == 'PASS' and not clash.violated:
                states[row.option_id] = 1.0
            elif clash is not None and clash.status == 'WARN' and clash.violated:
                # The clash remains advisory; this option is still available to
                # the allocator, but does not count as observed clash-free.
                states[row.option_id] = 0.0
            else:
                states[row.option_id] = np.nan
        values = list(states.values())
        result.at[rid,'n_clash_free_options'] = sum(values) if all(pd.notna(v) for v in values) else np.nan
        choices = requested.get(rid, [])
        alternatives, minutes = [], []
        for oid in choices:
            if oid not in states:
                continue
            others = [v for c,v in states.items() if c != oid]
            alternatives.append(sum(others) if all(pd.notna(v) for v in others) else np.nan)
            rules = checks[(rid,oid)]
            clash = next((r for r in rules if r.rule == 'R5'), None)
            original = table.at[rid,'asked_clash_minutes']
            # A boolean rule cannot supply a fabricated duration.
            minutes.append(0.0 if clash and clash.status == 'PASS' else
                original if clash and clash.status == 'WARN' and clash.violated
                and pd.notna(original) and float(original)>0 else np.nan)
        for col,values in [('asked_n_clash_free_alternatives',alternatives),('asked_clash_minutes',minutes)]:
            result.at[rid,col] = values[0] if values and all(pd.notna(v) for v in values) and len(set(values)) == 1 else np.nan
    return result


def check_candidates(checker, options):
    results = {}
    original = checker.request
    cache = {}
    def request(rid):
        if rid not in cache:
            cache[rid] = original(rid)
        return cache[rid]
    checker.request = request
    for row in options.itertuples():
        source = checker._requests.get(row.request_id)
        if source is None or str(int(source['term_code'])) != str(row.term_code):
            raise ValueError('Candidate/request semester mismatch')
        results[(row.request_id,row.option_id)] = checker.check(row.request_id,row.option_id,stop_on_fail=False)
    return results


def audit_records(checks):
    return [{'request_id':rid,'option_id':oid,'rules':[asdict(r) for r in rules]}
            for (rid,oid),rules in checks.items()]
