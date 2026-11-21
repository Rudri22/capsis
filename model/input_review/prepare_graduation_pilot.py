"""Prepare or summarize a blinded staff pilot; never label training data or train."""

import argparse
import json
import re
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parent
MODEL = WORK.parent
sys.path.insert(0, str(MODEL))

from capsis_model.checklist_inputs import sha256  # noqa: E402
from capsis_model.graduation_pilot import compare_reviews, make_pilot  # noqa: E402
from input_review.prepare_graduation_need import read_csv_text  # noqa: E402

STAFF_INSTRUCTIONS = """# Independent staff review: graduation timing need

Use only the masked archived facts attached to each case by the coordinator.
Do not consult the original decision or another reviewer's answers. The packet
includes no original actions, predictions, sampling buckets or source comments.
Recorded major/standing and the 2025-26 catalogue role are context, not verified
remaining requirements. Confirm the applicable curriculum and personal facts.

For course_needed_to_graduate_on_time, use:
- 1: the course satisfies a remaining requirement and missing it in this term
  would delay planned graduation after considering feasible alternatives.
- 0: archived degree/advising evidence establishes graduation can happen on time
  without this course in this term, for example through an identified substitute.
- Blank: the historical remaining requirements, timing, alternatives or cutoff
  are not established. Record the missing evidence in evidence_gaps.

An elective can be necessary. An optional focus-area preference is separate;
E4 standing or a major-wide elective list alone supplies no graduation-need value.
Do not infer a personal focus area from the listed possible areas for the major.

Before a known label, the coordinator must establish and separately freeze the
actual request/batch cutoff from department archives. A later export timestamp
or current recollection does not establish it. Blank cutoff fields mean pending
verification, not permission to guess. Use archived records available at cutoff.

For each case reviewed, set review_status to reviewed, fill reviewer_id and a
timezone-aware reviewed_at, and set historical_outcome_seen to yes or no honestly.
Leave pending cases pending. Unknown after review is different from not reviewed.
For 1/0, cite degree_plan_reference and the archived source_kind/source_reference,
source_as_of, available_at and verified_by. Set degree_plan_applies_to_requested_term
to yes; record planned_graduation_term_at_cutoff as the department's six-digit
ordered term code (for example 202620), with graduation_timeline_reference.
That planned term must not precede the requested term. Describe the remaining
requirement, cite remaining_requirement_reference, and set remaining_requirement_status
to outstanding, satisfied or not_applicable.

For 1: status must be outstanding and requested_course_satisfies_requirement
must be yes; feasible_alternative_available_in_time must
be no, supported by alternative_details and alternative_reference. A recorded
timely substitute contradicts 1. Leave the graduation_without_course_* fields blank.
For 0: give graduation_without_course_reason, explanation and source reference.
Use feasible_alternative with outstanding status and yes for a documented timely
substitute or later completion plan, including alternative details/reference.
That alternative basis also needs requested_course_satisfies_requirement = yes.
Use requirement_already_met with satisfied status, or not_needed_for_degree
with not_applicable status and an explicit no for requested_course_satisfies_requirement;
both use not_applicable for the alternative assessment.
Unknown/unsupported basis stays blank rather than forcing either answer.

Incomplete or contradictory known claims are excluded from eligible agreement
and listed for evidence review, even if both reviewers enter the same value.
The original claims remain in the coordinator's queue; they are not converted
to training labels or counted as reviewed-unknown agreement.
These are structured consistency checks, not authentication of records or an
automatic understanding of every possible contradiction in free text.
Review time can be today; the factual
source must have been available by the historical cutoff.

Use a separate file for each independent reviewer. Do not edit the case/context
columns. When importing into a spreadsheet, keep those columns as text so their
identifiers, numeric spelling and timestamps remain unchanged. Finish and lock
both reviews before discussing disagreements or seeing
outcomes. The coordinator will measure descriptive agreement and request manual
adjudication; agreement does not automatically create a training label.
"""


def prepare(source_dir, out, *, term=202610, per_stratum=2, seed=49036, cutoffs=None, cutoff_hash=None):
    if out.exists():
        raise ValueError(f"Pilot already exists at {out}; no files overwritten")
    program_path = MODEL / "rules/program_courses.csv"
    paths = [source_dir / name for name in ("manifest.json", "schema.json", "working_data.csv")]
    paths += [program_path, Path(__file__).resolve(), MODEL / "capsis_model/graduation_pilot.py",
              MODEL / "capsis_model/graduation_need.py", WORK / "prepare_graduation_need.py"]
    if (cutoffs is None) != (cutoff_hash is None):
        raise ValueError("Supply independent cutoff file and previously frozen SHA-256 together")
    if cutoffs is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", cutoff_hash) or sha256(cutoffs) != cutoff_hash.lower():
            raise ValueError("Independent cutoff hash mismatch")
        paths.append(cutoffs)
    before = {str(path): sha256(path) for path in paths}
    if cutoffs is not None and before[str(cutoffs)] != cutoff_hash.lower():
        raise ValueError("Independent cutoff changed after its pinned hash was checked")
    source = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    schema = json.loads((source_dir / "schema.json").read_text(encoding="utf-8"))
    if (schema["input_count"] != 35 or len(schema["input_columns"]) != 35
            or len(set(schema["input_columns"])) != 35
            or set(schema["input_columns"]) & {"request_id", "student", "term_code", "course", "label_flagged", "decision"}
            or schema["target_column"] != "decision"):
        raise ValueError("Pilot must start from the preserved 35-input dataset")
    for name in ("working_data.csv", "schema.json"):
        if sha256(source_dir / name) != source["output_sha256"][name]:
            raise ValueError("Original 35-input source checksum mismatch")
    table = read_csv_text(source_dir / "working_data.csv")[0].set_index("request_id")
    expected = set(schema["input_columns"] + ["student", "term_code", "course", "label_flagged", "decision"])
    if (len(table) != 930 or table.student.nunique() != 470 or set(table.columns) != expected
            or table.student.str.strip().eq("").any()):
        raise ValueError("Pilot source differs from the frozen 930-request / 470-student cohort")
    programs = read_csv_text(program_path)[0]
    archives = read_csv_text(cutoffs)[0] if cutoffs is not None else None
    packet = make_pilot(table, programs, term=term, per_stratum=per_stratum, seed=seed, cutoffs=archives)
    if before != {str(path): sha256(path) for path in paths}:
        raise ValueError("Source changed while preparing the pilot")
    staff_dir, private_dir = out / "staff", out / "coordinator_only"
    staff_dir.mkdir(parents=True)
    private_dir.mkdir()
    for name in ("reviewer_A", "reviewer_B"):
        packet[name].to_csv(staff_dir / f"{name}.csv", index=False)
    (staff_dir / "INSTRUCTIONS.md").write_text(STAFF_INSTRUCTIONS, encoding="utf-8")
    for name in ("private_key", "strata", "cutoff_template"):
        packet[name].to_csv(private_dir / f"{name}.csv", index=False)
    cases = len(packet["private_key"])
    population = int(packet["strata"].population_requests.sum())
    missing = int(packet["strata"].shortfall.sum())
    readme = ["# Graduation-need staff pilot", "",
              f"Term: {term}. Population: {population} requests. Selected: {cases} (up to {12 * per_stratum}).",
              f"Seed fixed at {seed}; {per_stratum} per catalogue-group x historical-action stratum. Shortfall: {missing}.", "",
              "Give staff INSTRUCTIONS.md and their own reviewer CSV from staff/. Do not share coordinator_only/ or the whole folder.",
              "First establish genuine per-request/batch cutoffs with the department using coordinator_only/cutoff_template.csv. Do not invent missing dates.",
              "If cutoffs were not supplied, this is a review-preparation packet. Rebuild to a NEW directory with the same seed and a separately verified/pinned cutoff file before known labels.",
              "Use the existing approved identity map privately to retrieve the right student archives for each case. No new identities are guessed or reconstructed.",
              "Attach masked pre-cutoff degree/remaining-credit/alternative-course facts to each case; remove historical actions and later resolution notes before staff review.",
              "Have two different staff reviewers complete separate files independently before seeing each other's answers or the outcome.",
              "The coordinator sees outcomes for sampling and must not act as an outcome-blind reviewer. Blinding and reviewer identities are declarations that still require human oversight.",
              "Keep the original blank forms. Store completed copies separately and freeze their hashes before comparison/adjudication.",
              "Use the summarize command only after staff review. It reports reviewed unknowns separately from pending cases, excludes outcome-exposed pairs from blind agreement and creates a blank adjudication queue.",
              "Balanced strata are exploratory, not representative accuracy data. Multiple requests can belong to one student; no independent-sample confidence or model superiority is claimed.",
              "Catalogue roles are from the saved 2025-26 reference. Individual cohort applicability and historical source timing still need review. Existing outcome flags remain in the private key.",
              "The original 35 inputs and targets remain unchanged. This pilot creates no training labels, model scores or allocator changes.", ""]
    (out / "README.md").write_text("\n".join(readme), encoding="utf-8")
    outputs = [p for p in out.rglob("*") if p.is_file()]
    manifest = {"term": term, "seed": seed, "per_stratum": per_stratum,
                "population_requests": population, "selected_cases": cases, "shortfall": missing,
                "independent_cutoffs_sha256": cutoff_hash.lower() if cutoff_hash else None,
                "status": "staff_review_and_archived_evidence_pending", "training_performed": False,
                "training_labels_created": 0, "source_sha256_before": before,
                "source_sha256_after": {str(path): sha256(path) for path in paths},
                "output_sha256": {p.relative_to(out).as_posix(): sha256(p) for p in outputs}}
    if manifest["source_sha256_before"] != manifest["source_sha256_after"]:
        raise ValueError("Source changed before finalizing the pilot")
    (private_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Pilot term: {term} | Selected requests: {cases} | Stratum shortfall: {missing}")
    print(f"Staff instructions: {staff_dir / 'INSTRUCTIONS.md'}")
    print(f"Pilot report: {out / 'README.md'}")
    print("Review templates only; original 35 values and targets unchanged; no training performed.")


def summarize(pilot, reviewer_a, reviewer_b, out):
    if out.exists():
        raise ValueError("Summary output already exists; no files overwritten")
    manifest_path = pilot / "coordinator_only/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not manifest.get("source_sha256_before") or manifest["source_sha256_before"] != manifest.get("source_sha256_after"):
        raise ValueError("Pilot source manifest is missing or records changed inputs")
    # Seal the pilot context and sampling key, never trust an edited case map.
    key_path = pilot / "coordinator_only/private_key.csv"
    if sha256(key_path) != manifest["output_sha256"]["coordinator_only/private_key.csv"]:
        raise ValueError("Sealed pilot key changed")
    if reviewer_a.resolve() == reviewer_b.resolve():
        raise ValueError("Provide separate independent reviewer files")
    paths = [manifest_path, key_path, reviewer_a, reviewer_b, Path(__file__).resolve(),
             MODEL / "capsis_model/graduation_pilot.py", MODEL / "capsis_model/graduation_need.py"]
    before = {str(path): sha256(path) for path in paths}
    key = read_csv_text(key_path)[0]
    if key.prediction_cutoff.ne("").any() and not manifest["independent_cutoffs_sha256"]:
        raise ValueError("Known pilot cutoffs were not independently frozen at preparation")
    a, b = read_csv_text(reviewer_a)[0], read_csv_text(reviewer_b)[0]
    summary, coverage, queue = compare_reviews(key, a, b)
    if before != {str(path): sha256(path) for path in paths}:
        raise ValueError("A review/source changed during comparison")
    out.mkdir(parents=True)
    (out / "agreement.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    coverage.to_csv(out / "coverage_by_term_outcome.csv", index=False)
    queue.to_csv(out / "adjudication_queue.csv", index=False)
    report = ["# Staff pilot: descriptive agreement", "", json.dumps(summary, indent=2), "",
              "Pending cases do not count as reviewed unknowns. Outcome-exposed pairs are excluded from blind agreement.",
              "Known claims need applicable graduation timing, remaining-requirement evidence and a consistent alternative assessment. No also needs an explicit documented basis for graduating without this course.",
              "Incomplete/contradictory claims are excluded from eligible/known agreement and supported yes/no coverage, even when the raw answers match. Raw claims and per-reviewer support issues remain in the adjudication queue.",
              "Coverage separates claimed_yes/claimed_no, supported yes/no, reviewed unknowns, pending and incomplete_or_contradictory cases.",
              "Agreement including unknowns can be high when useful coverage is zero; inspect paired_known and yes/no/unknown coverage.",
              "Balanced sampling and repeated students limit generalization. These are staff-review diagnostics, not model accuracy.",
              "Blinding and independent reviewer identities are recorded declarations, not independently authenticated by this script.",
              "The adjudication column is blank even for agreements. Authenticate evidence and resolve cases before any training ingestion.",
              "Coordinator-only output: it contains historical actions for analysis after independent review; do not give it to reviewers before their labels are locked.",
              "No training labels, targets, model or allocator were changed.", ""]
    (out / "report.md").write_text("\n".join(report), encoding="utf-8")
    receipt = {"source_sha256_before": before,
               "source_sha256_after": {str(path): sha256(path) for path in paths},
               "training_labels_created": 0, "training_performed": False,
               "output_sha256": {name: sha256(out / name) for name in
                                 ("agreement.json", "coverage_by_term_outcome.csv", "adjudication_queue.csv", "report.md")}}
    if receipt["source_sha256_before"] != receipt["source_sha256_after"]:
        raise ValueError("A review/source changed before finalizing comparison")
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Agreement report: {out / 'report.md'}")
    print("Staff comparison only; no final training labels or model training created.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--source-dir", type=Path, default=WORK / "outputs/02_graduation_year_with_baseline")
    prep.add_argument("--out", type=Path, default=WORK / "outputs/04_graduation_need_staff_pilot")
    prep.add_argument("--term", type=int, default=202610)
    prep.add_argument("--per-stratum", type=int, default=2)
    prep.add_argument("--seed", type=int, default=49036)
    prep.add_argument("--cutoffs", type=Path)
    prep.add_argument("--cutoffs-sha256")
    compare = commands.add_parser("summarize")
    for name in ("pilot", "reviewer-a", "reviewer-b", "out"):
        compare.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.source_dir.resolve(), args.out.resolve(), term=args.term,
                per_stratum=args.per_stratum, seed=args.seed,
                cutoffs=args.cutoffs.resolve() if args.cutoffs else None, cutoff_hash=args.cutoffs_sha256)
    else:
        summarize(args.pilot.resolve(), args.reviewer_a.resolve(), args.reviewer_b.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
