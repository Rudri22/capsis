"""Build the application review PDF from the current public criterion map."""

import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
index = json.loads((ROOT / "docs/final-review.json").read_bytes())
current = json.loads((ROOT / "docs/allocation-policy-evidence.json").read_bytes())
summary = current["summary"]["tree_allocator"]
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="ReviewBody", fontName="Helvetica", fontSize=8.5,
                          leading=12, spaceAfter=5, alignment=TA_LEFT))
styles.add(ParagraphStyle(name="ReviewHeading", fontName="Helvetica-Bold", fontSize=12,
                          leading=15, spaceBefore=9, spaceAfter=5, keepWithNext=True,
                          textColor=colors.HexColor("#820037")))
styles.add(ParagraphStyle(name="ReviewSmall", parent=styles["ReviewBody"], fontSize=8,
                          leading=10, textColor=colors.HexColor("#595459")))
styles.add(ParagraphStyle(name="Hero", fontName="Helvetica-Bold", fontSize=36,
                          leading=39, spaceAfter=14, textColor=colors.HexColor("#820037")))
styles.add(ParagraphStyle(name="Deck", parent=styles["ReviewBody"], fontSize=16,
                          leading=21, spaceAfter=17))
styles.add(ParagraphStyle(name="Metric", fontName="Helvetica-Bold", fontSize=25,
                          leading=30, textColor=colors.HexColor("#820037")))
story = []


def add(text, style="ReviewBody"):
    story.append(Paragraph(escape(text), styles[style]))


add("EECE 490  /  APPLICATION PROJECT  /  " + index["reviewed_on"], "ReviewSmall")
story.append(Spacer(1, 20))
add("CAP-SIS", "Hero")
add("From departmental requests to explainable, feasible course decisions.", "Deck")
add("A working staff-review application grounded in real departmental records, "
    "combining a frozen decision tree, shared-room constraints and human judgment "
    "in one inspectable workflow.")
metrics = [(str(summary["requests"]), "real requests evaluated"),
           (str(summary["students"]), "students represented"),
           (str(summary["offers_or_confirmations"]), "supported outcomes")]
cards = Table([[ [Paragraph(value, styles["Metric"]),
                  Paragraph(label, styles["ReviewSmall"])] for value, label in metrics]],
              colWidths=[170] * 3)
cards.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F6F1EC")),
                          ("VALIGN", (0, 0), (-1, -1), "TOP"),
                          ("LEFTPADDING", (0, 0), (-1, -1), 14),
                          ("TOPPADDING", (0, 0), (-1, -1), 12),
                          ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
story.append(cards)
add(f"{summary['new_seat_suggestions']} new suggestions + "
    f"{summary['existing_confirmations']} existing confirmations; "
    f"{summary['unresolved_reviews']} cases remain for staff. "
    f"Policy: {current['allocation_policy']}. No official registrations are created.", "ReviewSmall")
add("One classroom. One physical limit.", "ReviewHeading")
add("Cross-listed courses draw from a shared balance: 40 physical places minus "
    "25 undergraduate and 8 graduate registrations leaves 7 places together. "
    "The fresh browser task verified one agreement leaves 6, persists after reload "
    "and preserves the original model recommendation.")
add("Resilience demonstrated, not assumed", "ReviewHeading")
add("The replay audit finds zero additional physical violations and no known "
    f"clashes across {summary['new_seat_suggestions']} new suggestions. Earlier "
    "room-evidence loss and recovery experiments remain historical checks of "
    "their recorded policy; a changed policy needs fresh recovery verification.")
add("Engineering decisions backed by experiments", "ReviewHeading")
add("The complete selected pipeline supports 158 requests versus 133 for a naive "
    "requested-section-only rule, with 30 versus 55 reviews. That rule uses no "
    "learned model, alternative search or allocator. Stronger archived controls "
    "remain visible: a standalone policy supports 160 and a three-input learned "
    "tree supports 158. Beating the naive reference does not prove ML or all ten "
    "inputs necessary. The frozen deployment is unchanged; future assessment "
    "must compare adequate simpler candidates honestly.")
add("Read the achievements. Verify the evidence.", "ReviewHeading")
add("Narrative: docs/project-achievements.txt. Criterion map: docs/final-review.json. "
    "Public integrity check: python scripts/check_review_evidence.py. Fresh UI task: "
    "docs/criterion10-working-application.txt. Full comparison: "
    "docs/reviewer-reproduction.txt, with authorized private packet access.")
add("Evidence scope: archived Fall evaluation with reconstructed starting occupancy; "
    "no future-semester guarantee or measured labor saving. All marks belong to "
    "the grader. The following pages connect all thirteen criteria to results and limits.",
    "ReviewSmall")
for row in index["criteria"]:
    if row["id"] in (1, 5, 10):
        story.append(PageBreak())
        add({1: "01 / Purpose, value and design", 5: "02 / Evidence, safety and recovery",
             10: "03 / Application, reliability and reproduction"}[row["id"]], "ReviewHeading")
    start = len(story)
    add(f"{row['id']}. {row['title']}", "ReviewHeading")
    add(row["achievement"])
    add(row["why_it_matters"], "ReviewSmall")
    add("Result: " + row["verified_result"])
    paths = [path for path in row["evidence"] if path != "docs/allocation-policy-evidence.json"]
    add("Verify: " + "; ".join(paths), "ReviewSmall")
    add("Qualification: " + row["qualification"], "ReviewSmall")
    block = story[start:]
    del story[start:]
    story.append(KeepTogether(block))
story.append(PageBreak())
add("04 / A result the reviewer can inspect", "ReviewHeading")
add("The value is the complete decision-support system", "Deck")
add("The project joins a real departmental task, a measurable success definition, "
    "constrained model inference, interpretable review, tested failure recovery "
    "and a repeatable evaluation. Each component connects to a concrete staff "
    "action and a preserved record.")
add("The comparison, with its trade-offs", "ReviewHeading")
add(f"The complete system supports {summary['offers_or_confirmations']} requests; "
    f"{summary['unresolved_reviews']} remain for staff. Exact historical CRNs match "
    f"on {summary['exact_department_crn_matches']}/188 requests. Projected room-fill "
    f"spread is {summary['projected_room_fill_spread_pp']:.2f} percentage points. "
    "The department's 181 historical grants are the operational reference. "
    "Different evidence and supervised unresolved cases limit this comparison.")
add("Tree-category agreement is 127/188 against interpreted targets versus 128/188 "
    "for always-requested. The project does not claim category superiority; its "
    "evaluation follows feasible course access before exact historical matching.")
add("Verification and handoff", "ReviewHeading")
add("The grader still completes their fresh UI task and independent rerun using "
    "authorized access. The real departmental flag -> staff correction -> rerun "
    "demonstration remains deferred at the user's request. Team members provide "
    "their own contribution and defense. See docs/final-review-actions.txt.")
add("Reported confirmations are credited with their source: the user reports "
    "professor acceptance of the snapshot/staff-handoff constraint, department "
    "verification of decision-time inputs, testing-only use of Fall, department "
    "output review and real staff use. No names, original dates, written approval, "
    "timed savings or independent rerun are invented.")
add("The replay has reconstructed starting occupancy and prior inspection noted "
    "in historical reports. Zero fitting/Fall request overlap is verified; inspection alone "
    "does not prove design influence. This latest reproduction is not a new blinded "
    "test. Future-semester guarantees, causal fairness, global balance optimality "
    "and unattended academic decisions are outside the demonstrated evidence.")
add("Latest verified local web suite: 589 passed, 1 skipped; nine capacity-rule tests passed. "
    "Historical PostgreSQL CI: "
    "560 passed, 2 skipped; pipeline: 75 passed; model: 145 passed. Four CI jobs "
    "passed on reviewed code 97dd902. Seventeen public evidence checks pass. "
    "Receipts retain their own source hashes; the report is presentation, not a new experiment.",
    "ReviewSmall")
add("Review source: " + index["pull_request"] + " / " + index["branch"]
    + "; verified runtime " + index["reviewed_code"],
    "ReviewSmall")
add("Scoring: thirteen 0/1/3/5 criteria scaled by 55/65. No mark is awarded by this "
    "report; instructor team review (35) and individual defense (10) are separate.", "ReviewSmall")


def footer(canvas, doc):
    canvas.setStrokeColor(colors.HexColor("#820037"))
    canvas.line(42, 32, A4[0] - 42, 32)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(42, 20, "CAP-SIS | Evidence review, not an assigned grade")
    canvas.drawRightString(A4[0] - 42, 20, str(doc.page))


target = ROOT / "output/pdf/CAP-SIS-grading-readiness.pdf"
target.parent.mkdir(parents=True, exist_ok=True)
SimpleDocTemplate(str(target), pagesize=A4, leftMargin=42, rightMargin=42,
                  topMargin=36, bottomMargin=45, title="CAP-SIS Final Application Review").build(
                      story, onFirstPage=footer, onLaterPages=footer)
print(target)
