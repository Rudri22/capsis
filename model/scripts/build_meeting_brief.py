"""Build an aggregate-only printable meeting brief from the completed study."""

import argparse
import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

NAVY, BLUE, TEAL, RED, GREY = "#14324B", "#457B9D", "#287F77", "#AE4E45", "#52616B"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    data = json.loads(Path(args.results).read_text(encoding="utf-8"))
    if data.get("protocol_commit") != "96b9ffa9144a8bc0b50bb625e7d186852db7d035":
        parser.error("This narrative is specific to the frozen 19 November protocol")
    if data["cohort"]["requests"] != 881 or data["cohort"]["flagged"] != 267:
        parser.error("Revise the meeting narrative for a different study cohort")
    out = Path(args.out)
    if out.exists():
        parser.error("Brief destination already exists")
    out.parent.mkdir(exist_ok=True, parents=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    pages = []

    def page(title, subtitle):
        fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
        fig.text(0.075, 0.954, "CAP-SIS  /  EECE 490", fontsize=10, color=TEAL, weight="bold")
        fig.text(0.075, 0.913, title, fontsize=23, color=NAVY, weight="bold")
        fig.text(0.075, 0.884, subtitle, fontsize=10, color=GREY)
        fig.add_artist(plt.Line2D([0.075, 0.925], [0.868, 0.868], color="#D5DFE5", linewidth=1))
        pages.append(fig)
        return fig

    def paragraph(fig, y, title, body, *, size=10.4):
        fig.text(0.075, y, title, fontsize=12.2, color=NAVY, weight="bold", va="top")
        y -= 0.027
        wrapped = textwrap.fill(body, width=94 if size <= 10.4 else 88)
        fig.text(0.075, y, wrapped, fontsize=size, color="#253440", va="top", linespacing=1.5)
        return y - 0.0185 * (wrapped.count("\n") + 1) - 0.027

    def grid(fig, y, headers, rows, *, height=0.18, widths=None, font=9):
        ax = fig.add_axes([0.075, y - height, 0.85, height])
        ax.axis("off")
        tab = ax.table(
            cellText=rows,
            colLabels=headers,
            cellLoc="left",
            colLoc="left",
            bbox=[0, 0, 1, 1],
            colWidths=widths,
        )
        tab.auto_set_font_size(False)
        tab.set_fontsize(font)
        for (r, _), cell in tab.get_celld().items():
            cell.set_edgecolor("#DAE3E8")
            cell.set_linewidth(0.5)
            cell.PAD = 0.10
            if r == 0:
                cell.set_facecolor(NAVY)
                cell.set_text_props(color="white", weight="bold")
            else:
                cell.set_facecolor("#F1F6F7" if r % 2 else "white")
        return y - height - 0.035

    def m(run, evaluation="student-crossfit", model="tree"):
        return next(
            r
            for r in data["metrics"]
            if r["run"] == run and r["evaluation"] == evaluation and r["model"] == model
        )

    fig = page(
        "Measured progress. Clear limits.",
        "Karen El Helayel  |  Professor meeting: 20 November 2026",
    )
    y = paragraph(
        fig,
        0.827,
        "The result to present",
        "We reproduced the guarded baseline exactly and completed a predeclared development study. Requested-course information improves recognition of historical department action types. That improvement does not survive the chronological checks, so a better real allocation system has not yet been demonstrated.",
    )
    y = grid(
        fig,
        y,
        ["Same 881 requests", "Before", "Nested study"],
        [
            ["Tree: exact action accuracy", "57.7%", "61.6%"],
            ["Tree: balanced accuracy", "29.3%", "48.7%"],
            ["Forest reference: exact action accuracy", "59.9%", "67.5%"],
            ["Forest reference: balanced accuracy", "34.0%", "63.0%"],
        ],
        height=0.18,
        widths=[0.60, 0.18, 0.22],
    )
    y = paragraph(
        fig,
        y,
        "Why this is more informative than one accuracy number",
        "The forest reference recognizes 85.0% of historical new-section actions and 53.3% of rejection labels in student-grouped crossfit. However, only 30 requests are labelled rejected, 25 of them in the newest development term. Alternative-section recall is still only 38.0%.",
    )
    y = paragraph(
        fig,
        y,
        "The finding that determines the next step",
        "Neither learned model consistently beats the majority baseline when predicting later semesters from earlier ones. The nested tree falls to 23.3% in the first chronological split. Unseen courses, few earlier rejection examples and uncertain labels need attention before more tuning.",
    )
    paragraph(
        fig,
        y,
        "What to ask the professor",
        "Help obtain dated request-time registrations, section capacities, complete meetings, approved exceptions and documented staff decision reasons. Those records are necessary to test actual course access and section balance.",
    )

    fig = page(
        "What the experiment changed",
        "Fixed labels and cohort  |  Four feature profiles  |  Nested selection",
    )
    y = paragraph(
        fig,
        0.827,
        "Frozen evidence and comparison",
        "881 labelled requests from 453 students; development terms 202520, 202610 and 202620. Every feature comparison retained the same labels and seven outer splits. The older 68.3% result used 930 requests with reconstructed inputs, so it is not a direct baseline for this study.",
    )
    y = grid(
        fig,
        y,
        ["Form-derived profile", "Tree accuracy", "Forest accuracy"],
        [
            ["Major + raw class + error", "57.7%", "59.9%"],
            ["Normalize the class wording", "56.8%", "58.6%"],
            ["Add course level / suffix context", "57.7%", "59.0%"],
            ["Also include requested course", "61.7%", "68.9%"],
        ],
        height=0.18,
        widths=[0.58, 0.21, 0.21],
    )
    y = paragraph(
        fig,
        y,
        "What worked, and what did not",
        "Normalization alone did not improve measured performance. Most of the gain came from the course identity. The 68.9% forest result is a fixed-setting feature comparison, not the score of the nested selection procedure and not a fresh final-test score.",
    )
    y = paragraph(
        fig,
        y,
        "How selection was controlled",
        "A declared grid considered four profiles, depths 2-6, minimum leaves 5/10/20, none/mild/balanced weighting and new-section bars 0.70/0.85: 360 combinations. Inner student-grouped four-class macro F1 selected the tree setting. Encoders and weights were learned only within the relevant training split.",
    )
    paragraph(
        fig,
        y,
        "Experimental refit configuration",
        "Form-course; maximum depth 6; minimum leaf 5; mild weighting; new-section threshold 0.70. The refit has no independent performance score. Outer folds can select different settings. A new-section recommendation does not authorize an opening, and its weighted leaf score is not a calibrated probability of feasibility.",
    )

    fig = page(
        "Understand all four actions",
        "Nested seed-0 student-crossfit  |  One prediction per request",
    )
    y = grid(
        fig,
        0.827,
        ["Historical action", "n", "Tree recall", "Forest recall"],
        [
            [
                a.replace("requested section", "Requested section")
                .replace("another section", "Another section")
                .replace("new section", "New section")
                .replace("rejected", "Rejected"),
                sum(m("nested_seed0")["confusion"][i]),
                f"{m('nested_seed0')['recall'][a]:.1f}%",
                f"{m('nested_seed0', model='forest')['recall'][a]:.1f}%",
            ]
            for i, a in enumerate(data["cohort"]["class_order"])
        ],
        height=0.17,
        widths=[0.40, 0.10, 0.25, 0.25],
    )
    y = paragraph(
        fig,
        y,
        "Read these percentages correctly",
        "Recall means: of the requests with that historical action, how many received the same predicted action? It does not tell us whether the historical or predicted allocation was better. The forest's rejection precision is only 42.1%: most predicted rejections do not match a historical rejection.",
    )
    y = grid(
        fig,
        y,
        ["Disagreement intentions", "Tree", "Forest"],
        [
            ["Different action type", "338", "286"],
            ["Proposed grant / historical rejection", "17", "14"],
            ["Proposed denial / historical positive action", "10", "22"],
            ["Different positive action type", "311", "250"],
        ],
        height=0.16,
        widths=[0.65, 0.17, 0.18],
    )
    y = paragraph(
        fig,
        y,
        "Model explanation versus staff explanation",
        "Each private review case includes its out-of-fold tree path, leaf support and original outcome. Rules use plain language such as 'reported class E3 or above'. A rule explains the model's calculation; the department's reason still requires a dated case note, policy or approved exception.",
    )
    paragraph(
        fig,
        y,
        "Ready for a structured staff review",
        "358 tree review cases: 27 grant/reject disagreements first, 311 positive-action disagreements, then 20 randomly sampled agreement controls. The template has blank fields for existing holdings, feasible CRNs, staff rationale and evidence references. A rejected section change may leave the student already holding the course.",
    )

    fig = page(
        "Chronological checks change the story",
        "Deployment-oriented development diagnostics  |  No new blind test",
    )
    ax = fig.add_axes([0.13, 0.57, 0.76, 0.24])
    terms = [202610, 202620]
    x = np.arange(2)
    for offset, (label, run, model, color) in enumerate(
        [
            ("Majority", "nested_seed0", "majority", GREY),
            ("Baseline forest", "form-only", "forest", BLUE),
            ("Nested forest", "nested_seed0", "forest", TEAL),
            ("Nested tree", "nested_seed0", "tree", RED),
        ]
    ):
        values = [m(run, f"forward-term:{t}", model)["accuracy"] for t in terms]
        bars = ax.bar(x + (offset - 1.5) * 0.18, values, 0.16, label=label, color=color)
        ax.bar_label(bars, fmt="%.1f", fontsize=8, padding=3)
    ax.set(
        xticks=x,
        xticklabels=["202610  (n=460)", "202620  (n=253)"],
        ylabel="Exact action accuracy (%)",
        ylim=(0, 78),
    )
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.20), ncol=2, frameon=False, fontsize=8)
    ax.grid(axis="y", alpha=0.15)
    ax.set_axisbelow(True)
    y = paragraph(
        fig,
        0.52,
        "Why the first forward split is fragile",
        "After purging students also present in the target semester, only 111 requests remain for training. Of the 460 validation requests, 270 involve unseen courses; 442 map to the rare/unseen course category. The seed-0 nested tree predicts another section for 451 requests and rejection for 9.",
    )
    y = grid(
        fig,
        y,
        ["Sensitivity", "Crossfit accuracy", "Forward 202610", "Forward 202620"],
        [
            [
                name.replace("nested_", "").replace("_", " "),
                f"{m(name)['accuracy']:.1f}%",
                *[f"{m(name, f'forward-term:{t}')['accuracy']:.1f}%" for t in terms],
            ]
            for name in ["nested_seed0", "nested_seed7", "nested_seed42", "nested_unflagged_train"]
        ],
        height=0.17,
        widths=[0.30, 0.24, 0.23, 0.23],
        font=8,
    )
    paragraph(
        fig,
        y,
        "Unseen-course transfer also remains weak",
        "When whole courses are held out and validation students are purged, nested tree accuracy is 51.0% versus a 57.9% majority baseline. These results warn against treating course recognition as evidence of robust future-semester performance. Do not select a more flattering seed.",
    )

    fig = page(
        "Rudy's requirements still govern",
        "A classifier score does not certify a complete allocation plan",
    )
    y = paragraph(
        fig,
        0.827,
        "Completed allocation-policy experiment",
        "The opt-in research allocator preserves course access and documented priorities before per-course balance. Requested-section preference and learned scores cannot worsen the jointly achieved gap/dispersion vector at zero tolerance. The synthetic example serves the same 10 new accommodations with a 25/25 distribution instead of 30/20, reducing the gap from 25 pp to 0 pp.",
    )
    y = paragraph(
        fig,
        y,
        "Evidence gaps in the real departmental sources",
        "The separate audit found 87 public-limit conflicts, 76 timetable conflicts, 171 possible existing-course holdings and 116 petitions without approval evidence. Final-schedule reconstructions do not establish what was available when the request was made. No real allocation was certified by that audit.",
    )
    y = grid(
        fig,
        y,
        ["Needed for a valid comparison", "Current status"],
        [
            ["Historical/model exact CRNs and transfers", "Pending verified snapshots"],
            ["Actual new versus retained course access", "Unknown"],
            ["Fixed targets; starting section enrollment", "Not established"],
            ["All mandatory meetings and shared rooms", "Incomplete / conflicting"],
            ["Per-course gap and dispersion", "Not yet valid to calculate"],
            ["Concrete authorized new-section proposals", "Evidence required"],
        ],
        height=0.23,
        widths=[0.63, 0.37],
        font=8.5,
    )
    paragraph(
        fig,
        y,
        "What has been prepared without inventing values",
        "Private per-course action diagnostics cover 104 term/course groups. Action percentages use all evaluated requests in each group. Actual course access, balance and hard-violation counts remain blank where evidence is missing. Unknown is not zero. Plan-level selection and real model-versus-department superiority remain pending.",
    )

    fig = page(
        "Next steps for a stronger model", "Evidence first, then a bounded development experiment"
    )
    y = 0.827
    for title, body in [
        (
            "1  Confirm the original evidence",
            "Obtain dated registration/move histories, complete offered inventory and mandatory meetings, fixed usable capacities, per-course budgets and the original form-export editing history.",
        ),
        (
            "2  Explain decisions with the department",
            "Review prioritized cases and agreement controls. Record existing holdings, applicable restrictions, approved exceptions, documented priorities and the actual staff reason. Preserve historical labels; version any adjudicated target separately.",
        ),
        (
            "3  Add verified features and re-evaluate",
            "Freeze request-time provenance and missingness rules before the next experiment. Add more verified semesters when possible. Reuse grouped nested development validation, forward terms, rare-class metrics and sensitivity checks.",
        ),
        (
            "4  Evaluate the complete decision-support system",
            "Pass out-of-sample scores to every verified feasible candidate in the canonical allocator without pruning access. Compare full per-course plans under identical resources. Keep access and priority locks before zero-tolerance balance, requested sections and tie-breaking.",
        ),
        (
            "5  Reserve a genuinely new final evaluation",
            "Once development choices are fixed, evaluate on an untouched future cohort. Term 202710 was already inspected and was excluded from this study; it cannot become a new blind test.",
        ),
    ]:
        y = paragraph(fig, y, title, body, size=10)

    fig = page("What to say, and what to show", "A defensible research update for tomorrow")
    y = paragraph(
        fig,
        0.827,
        "Suggested explanation",
        "We reproduced our baseline and tested a bounded set of improvements without using the excluded final semester. Course information improved historical action recognition: the nested forest reference reached 67.5% accuracy and 63.0% balanced accuracy. Chronological checks did not improve. That identified semester shift and missing request-time evidence as our next bottlenecks. The allocation-policy correction is tested synthetically; verified departmental snapshots are still needed for real allocation claims.",
    )
    y = paragraph(
        fig,
        y,
        "Uncertainty and label quality",
        "There are 267 flagged and 614 unflagged labels. Removing flagged labels from training reduced nested tree crossfit accuracy to 58.3%; those validation rows were still retained. The nested forest's accuracy gain over the guarded baseline is 7.6 pp, with a conditional student-bootstrap interval of 4.1 to 11.0 pp.",
    )
    y = paragraph(
        fig,
        y,
        "How to qualify that interval",
        "The interval resamples whole students using fixed out-of-fold predictions. It excludes model-refitting, course/term clustering and full search uncertainty, so it is not a deployment guarantee. Report the failed forward checks alongside it.",
    )
    y = paragraph(
        fig,
        y,
        "Reproducibility and review",
        "The protocol was committed before fitting in draft PR 57, stacked on PR 56. Run manifests record input/output hashes, exact fitted code hashes, package versions and configurations; private files retain fold membership. Raw sources and historical labels were preserved. The guarded code excludes known post-decision inputs and checks group separation; master-form editing history is not certified.",
    )
    paragraph(
        fig,
        y,
        "Bring these artifacts",
        "This aggregate brief; the full Markdown report and metrics; the private staff review template for authorized departmental review. PR 57 contains reviewable code and aggregate findings. Exact CRN allocations and real superiority claims remain pending evidence. The experiment does not change live semester data or deploy a new policy.",
    )

    with PdfPages(
        out,
        metadata={
            "Title": "CAP-SIS development evidence - 20 November 2026",
            "Author": "Karen El Helayel",
            "Subject": "Development classifier study and request-time evidence requirements",
        },
    ) as pdf:
        for number, figure in enumerate(pages, 1):
            figure.text(
                0.075,
                0.038,
                "DEVELOPMENT EVIDENCE  /  EXPERIMENTAL  /  AGGREGATE DATA",
                fontsize=7.5,
                color=GREY,
            )
            figure.text(
                0.925, 0.038, f"{number} / {len(pages)}", fontsize=8, color=GREY, ha="right"
            )
            pdf.savefig(figure)
            figure.savefig(out.with_name(f"preview_{number}.png"), dpi=110)
            plt.close(figure)
    print(f"Saved {len(pages)} pages: {out}")


if __name__ == "__main__":
    main()
