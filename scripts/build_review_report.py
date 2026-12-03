"""Build the application review PDF from the current public criterion map."""

import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate

ROOT = Path(__file__).resolve().parents[1]
index = json.loads((ROOT / "docs/final-review.json").read_bytes())
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="ReviewBody", fontName="Helvetica", fontSize=9,
                          leading=13, spaceAfter=7, alignment=TA_LEFT))
styles.add(ParagraphStyle(name="ReviewHeading", fontName="Helvetica-Bold", fontSize=12,
                          leading=16, spaceBefore=12, spaceAfter=6, keepWithNext=True,
                          textColor=colors.HexColor("#820037")))
styles.add(ParagraphStyle(name="ReviewSmall", parent=styles["ReviewBody"], fontSize=8,
                          leading=11, textColor=colors.HexColor("#595459")))
story = []


def add(text, style="ReviewBody"):
    story.append(Paragraph(escape(text), styles[style]))


add("CAP-SIS | Final application evidence review", "Title")
add("3 December 2026 | 13 criteria scaled to 55 points", "ReviewSmall")
add("Reviewed code: " + index["reviewed_code"], "ReviewSmall")
add("Purpose and score boundary", "ReviewHeading")
add("This report maps claims to inspectable evidence. The earlier 55/55 was a "
    "provisional best-case self-assessment, not an awarded or guaranteed grade. "
    "The grader determines each 0/1/3/5 mark, then scales the raw total by 55/65. "
    "Instructor team review (35) and individual defense (10) are separate.")
add("Current verified release", "ReviewHeading")
add("PR72, branch codex/fall-walkthrough-website. PR70 Selected 10 tree -> standing "
    "guard -> downstream joint allocator; shared-physical-vacancies-v2. The "
    "allocator is never treated as a standalone competing model. No audit creates "
    "official university registration or silently replaces the selected model.")
add("Main outcomes and honest trade-offs", "ReviewHeading")
add("188 requests / 145 students: 161 supported outcomes = 153 new suggestions + "
    "8 existing registrations; 27 unresolved reviews; 111 exact department CRNs. "
    "Department recorded 181 grants and 7 rejections. Prepared tree agreement is "
    "127/188 (67.55%), versus 128/188 for always-requested. No category advantage "
    "over that baseline is claimed.")
add("Matched manual-rule substitute: 160 supported outcomes, 28 reviews, 29.36 pp "
    "room-fill spread versus CAP-SIS 161, 27 and 28.35 pp. The rule has 113 exact "
    "department CRNs versus 111. Primary access difference +0.53 pp; student-cluster "
    "95% interval [-1.10,+2.51]. The gain is small and uncertain, not decisive.")
add("Verification route", "ReviewHeading")
add("1. Read docs/current-workflow.txt and docs/final-review.json. 2. Run python "
    "scripts/check_review_evidence.py. 3. Complete the public synthetic browser task "
    "in docs/criterion10-working-application.txt. 4. Use the authorized private "
    "packet and docs/reviewer-reproduction.txt for the full comparison. Preserve "
    "the grader's own receipts rather than labelling project checks independent.")
add("Latest CI: all four jobs passed on 97dd902; PostgreSQL suite 560 passed / 2 "
    "skipped, pipeline 75 passed, model 145 passed. Local web suite 561 passed / "
    "1 skipped. CI: https://github.com/Rudri22/capsis/actions/runs/47076450405", "ReviewSmall")
for row in index["criteria"]:
    start = len(story)
    add(f"{row['id']}. {row['title']}", "ReviewHeading")
    add(row["claim"])
    add("Observed: " + row["verified_result"])
    add("Verify: " + "; ".join(row["evidence"]), "ReviewSmall")
    add("Qualification: " + row["qualification"], "ReviewSmall")
    block = story[start:]
    del story[start:]
    story.append(KeepTogether(block))
add("Final handoff and remaining actions", "ReviewHeading")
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
