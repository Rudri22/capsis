"""Write a plain-English reason for every request the selected model scored.

The decision tree reaches each recommendation by checking a fixed series of
points about the request. This walks that exact path for every request and
turns each check into a staff-friendly sentence (no symbols or thresholds),
then pairs it with what the system finally did (kept, suggested, or review).

Because the explanation is the tree's own decision path, it is the model's
actual reasoning, not an after-the-fact approximation. It runs on whatever
term the pipeline produced, so a future semester is explained the same way.

Inputs (both written by run_prepared_fall.py for every run):
  model_inputs_<model>.csv        the exact inputs the model scored
  fall_<model>_system_results.csv the recommendation and final action per request

Usage:
  python explain_decisions.py --results <results dir> --models <models dir> \
      --model selected --output "<results dir>/decision explanations.xlsx"
"""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.tree import _tree

# Staff-friendly phrasing for each model input: (lower / left side, higher / right side).
# Covers every input the selected model may split on; a retrain that uses a
# different subset still reads correctly. Unmapped inputs fall back below.
PHRASE = {
    'asked_fill_rank': ("the requested section was not among the most full",
                        "the requested section was one of the most full"),
    'asked_room_seats_left_at_open': ("the requested section had few room seats left when the form opened",
                                      "the requested section still had room seats when the form opened"),
    'asked_section_registered_requesters': ("few students had already registered for the requested section",
                                            "many students had already registered for the requested section"),
    'clash_free_alternatives': ("no clash-free alternative section was available",
                                "a clash-free alternative section was available"),
    'n_clash_free_options': ("no clash-free alternative section was available",
                             "a clash-free alternative section was available"),
    'class_level': ("the student is in an earlier year of study",
                    "the student is in a later year of study"),
    'course_total_requests_per_seat': ("the course had enough seats for the students who requested it",
                                       "the course had more requests than available seats"),
    'course_unmet_room': ("the course had little unmet room demand",
                          "the course had high unmet room demand"),
    'estimated_openings': ("few extra seats were expected to open up",
                           "many extra seats were expected to open up"),
    'higher_priority_competitors': ("few higher-priority students were competing for the same section",
                                    "several higher-priority students were competing for the same section"),
    'unresolved_priority_competitors': ("few higher-priority students were still unplaced for the same section",
                                        "several higher-priority students were still unplaced for the same section"),
    'requested_crn_requests': ("few students were competing for that exact section",
                               "many students were competing for that exact section"),
    'submit_rank': ("the student submitted their request early",
                    "the student submitted their request relatively late"),
    'joker': ("the student did not mark the request as flexible on the section",
              "the student marked the request as flexible on the section"),
    'other_course_jokers': ("few flexible requests existed elsewhere in the course",
                            "many flexible requests existed elsewhere in the course"),
}


def _phrase(feature_name, went_left):
    """Turn one encoded split into a plain clause. Handles one-hot `col=value`."""
    if '=' in feature_name:
        col, value = feature_name.split('=', 1)
        label = 'major' if col == 'major' else col.replace('_', ' ')
        return (f"the student's {label} is not {value}" if went_left
                else f"the student's {label} is {value}")
    low, high = PHRASE.get(feature_name,
                           (f"{feature_name.replace('_', ' ')} was lower",
                            f"{feature_name.replace('_', ' ')} was higher"))
    return low if went_left else high


def _clauses(tree, encoded_row, feature_names):
    """Walk the root-to-leaf path and collect one clause per input (deepest wins)."""
    t = tree.tree_
    node = 0
    picked = {}
    values = encoded_row.to_numpy(float)
    while t.children_left[node] != _tree.TREE_LEAF:
        fidx = t.feature[node]
        name = feature_names[fidx]
        went_left = values[fidx] <= t.threshold[node]
        picked[name] = _phrase(name, went_left)
        node = t.children_left[node] if went_left else t.children_right[node]
    return list(picked.values())


def _cell(value):
    if value is None:
        return ''
    s = str(value).strip()
    return '' if s in ('', 'nan', 'None', 'NaN') else s


def _outcome(row):
    requested = _cell(row.get('requested_crn'))
    proposed = _cell(row.get('proposed_crn'))
    review = _cell(row.get('staff_review'))
    if review:
        return f"This request was sent to staff for review. Reason: {review}"
    if proposed and requested and proposed == requested:
        return f"The system kept the student in the section they requested (CRN {requested})."
    if proposed and requested:
        return (f"The system suggested a different section (CRN {proposed}) "
                f"instead of the one requested (CRN {requested}).")
    if proposed:
        return f"The system proposed CRN {proposed}."
    return "This request was sent to staff for review."


def build(results_dir, models_dir, model='selected'):
    """Return a DataFrame of plain-English explanations, one row per request."""
    results_dir = Path(results_dir)
    fitted = joblib.load(Path(models_dir) / f'tree_{model}_inputs_final.joblib')
    tree, encoder, inputs = fitted['tree'], fitted['encoder'], fitted['inputs']

    features = pd.read_csv(results_dir / f'model_inputs_{model}.csv',
                           dtype={'request_id': str}).set_index('request_id')
    encoded = encoder.transform(features[inputs])
    names = list(encoded.columns)

    results = pd.read_csv(results_dir / f'fall_{model}_system_results.csv',
                          dtype=str).set_index('request_id')

    rows = []
    for rid in results.index:
        clauses = _clauses(tree, encoded.loc[rid], names)
        why = "The model saw that:\n" + "\n".join(f"• {c}" for c in clauses)
        level = features.loc[rid, 'class_level'] if 'class_level' in features.columns else None
        rows.append({
            'Request ID': rid,
            'Course': _cell(results.loc[rid].get('course')),
            'Student year': (f"E{int(float(level))}" if level not in (None, '') and not pd.isna(level) else ''),
            'Requested section (CRN)': _cell(results.loc[rid].get('requested_crn')),
            'Model recommendation': _cell(results.loc[rid].get('tree_prediction')),
            'What the system did': _outcome(results.loc[rid]),
            'Why the model decided this': why,
        })
    return pd.DataFrame(rows)


def to_excel(frame, output, term_label=''):
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "Read me"
    title = "CAP-SIS — why the model decided each request"
    if term_label:
        title += f" ({term_label})"
    intro = [
        (title, True),
        ("", False),
        (f"A plain-English reason for every one of the {len(frame)} requests the model scored.", False),
        ("Each row shows what the student asked for, the model's recommendation, what the", False),
        ("system did, and in plain words why the model reached that recommendation.", False),
        ("", False),
        ("How to read it:", True),
        ("- 'Model recommendation' is the category the decision tree assigned:", False),
        ("   requested section / another section / new section / rejected.", False),
        ("- 'What the system did' is the final action after the allocator checked seats,", False),
        ("   eligibility and alternatives (a kept or suggested section, or staff review).", False),
        ("- 'Why the model decided this' lists the points the model checked to reach its", False),
        ("   recommendation. These are the model's actual reasons: a decision tree reaches", False),
        ("   every decision by checking exactly these points, in order.", False),
        ("", False),
        ("The model is an aid for staff, not the final authority. Where it disagrees with", False),
        ("staff judgement, the reasons here show exactly what it was weighing.", False),
    ]
    for r, (text, bold) in enumerate(intro, 1):
        cell = ws0.cell(r, 1, text)
        cell.font = Font(bold=bold, size=13 if (bold and r == 1) else 11)
    ws0.column_dimensions['A'].width = 95

    ws = wb.create_sheet("Decisions")
    headers = list(frame.columns)
    fill = PatternFill("solid", fgColor="1F4E79")
    head_font = Font(bold=True, color="FFFFFF")
    for j, h in enumerate(headers, 1):
        c = ws.cell(1, j, h)
        c.fill = fill
        c.font = head_font
        c.alignment = Alignment(vertical='center', wrap_text=True)
    for r, (_, row) in enumerate(frame.iterrows(), 2):
        for j, h in enumerate(headers, 1):
            c = ws.cell(r, j, row[h])
            c.alignment = Alignment(vertical='top', wrap_text=True)
        # size the row to fit the bulleted reason so every line is visible
        lines = str(row['Why the model decided this']).count('\n') + 1
        ws.row_dimensions[r].height = max(15 * lines, 30)
    widths = {'Request ID': 14, 'Course': 12, 'Student year': 10, 'Requested section (CRN)': 14,
              'Model recommendation': 18, 'What the system did': 52, 'Why the model decided this': 75}
    for j, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(j)].width = widths.get(h, 20)
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 30
    wb.save(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, required=True, help='Results directory from run_prepared_fall.py')
    parser.add_argument('--models', type=Path, required=True, help='Directory with the fitted tree artifact')
    parser.add_argument('--model', default='selected', help="Model schema name (default 'selected')")
    parser.add_argument('--output', type=Path, required=True, help='Output .xlsx path')
    parser.add_argument('--term-label', default='', help='Optional label for the Read me, e.g. "Fall 2027-2028"')
    args = parser.parse_args()
    frame = build(args.results, args.models, args.model)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output.with_suffix('.csv'), index=False)
    to_excel(frame, args.output, args.term_label)
    print(f"Wrote {args.output} ({len(frame)} requests)")


if __name__ == '__main__':
    main()
