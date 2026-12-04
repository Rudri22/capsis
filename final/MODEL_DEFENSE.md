# Why CAP-SIS uses a decision tree

## The decision we ask the model to make

**The tree recommends what kind of response to consider. The allocator finds a section within that category, subject to the timetable and shared room limits. Staff decide what to approve.** A department rule can say whether a seat is physically possible. The tree serves a different purpose: it learns how the department has historically responded when factors such as course demand, pressure on the requested section, and feasible alternatives interact.

This is a case for using ML as part of decision support. The Fall evidence supports its value in several comparisons. It also gives us specific conditions under which a simpler policy deserves consideration.

## Why we picked this approach

1. **A snapshot of an available seat tells only part of the story.** The tested requested-first capacity rule keeps the requested category whenever the requested section has room in its opening snapshot. The tree can distinguish a less contested section from a more contested one even while the opening seat count stays the same. That can give the allocator a different route to explore.
2. **The same seat count can have different implications for different timetables.** An alternative that fits one student's timetable may be unavailable to another. Under course-wide shortage, the tree can distinguish between cases it routes to staff for a potential new section and cases it routes to an existing alternative. The allocator checks actual feasibility before proposing a section.
3. **We can test the contribution of learning with the inputs held equal.** A three-input tree and the three-input capacity rule used the same inputs and downstream allocator. In that retrospective comparison, the learned control supported **158 instead of 148 requests**, a **5.32 percentage-point** gain with a paired student-bootstrap interval of **1.66 to 9.18 points**. This is the clearest evidence that learning helped against the specific hand-written rule. [Information-control follow-up](../experiments/model-studies/Retrospective%20capacity%20diagnostics/Comparison.txt)
4. **A shallow tree gives reviewers a trace they can inspect.** The website shows the inputs that were actually used on the saved decision path. Selecting another section updates the current seat and timetable checks while preserving the original recommendation. Staff can record an override and the reason. [How the website explains recommendations](../docs/model-release-pr70.md#department-explanations)
5. **We tested credible alternatives and kept the release choice accountable.** On the final Fall comparison, the ten-input tree matched **127/188** department categories, versus **123/188** for gradient boosting and **122/188** for random forest with the same ten inputs. The selected tree supported **158** requests through the common allocator, versus **135** for boosting and **137** for forest. Always-requested matched **128** categories but supported **133** requests. That is why we report both label agreement and useful course proposals. [Final baseline comparison](results/baselines/Comparison.txt) · [Predictor counts](results/baselines/results.json)

## Cases to walk through

The first three rows are paired synthetic inputs run through the **frozen scorer** and the actual **three-input requested-first capacity rule**. They demonstrate how each system responds to a controlled feature change. They are illustrative category predictions. Which outcome staff would prefer still depends on the case and the evidence.

| Case | What changes | Frozen tree | Tested capacity rule |
|---|---|---|---|
| **Same seven opening seats, different demand rank** | The requested section moves from a less contested to a more contested rank. An alternative fits in both cases. | Requested section → another section | Requested section in both |
| **Same twelve opening seats, more students competing for that CRN** | The number of requests for the exact CRN changes from 18 to 25. | Requested section → another section | Requested section in both |
| **Course-wide shortage, a second alternative fits** | Demand exceeds available room space by 12. The requested section has four opening places. The number of clash-free alternatives changes from one to two. | New-section review → another section | Requested section in both |
| **Cross-listed courses share a room** | A 40-seat room has 25 students from one listing and eight from the other. Staff agree to a single new placement. | The allocator and approval ledger reduce shared availability from seven to six across both listings. | Any sound alternative needs the same shared physical constraint. |
| **Room confirmation disappears after generation** | Staff try to approve an earlier proposal after the room becomes unverified. | The approval check blocks it. Restoring confirmation allows approval, and a duplicate submission spends no extra seat. | Any sound alternative needs the same current-evidence check. |
| **Staff disagree with the proposed section** | The tree and allocator suggest section 2 (99002). Staff choose section 1 (99001), which passes the current checks. | The original suggestion remains visible. The staff choice persists, appears in the completed export, and does not change official registration. | Human authority is part of the workflow regardless of predictor. |

[Synthetic inputs and expected outputs](results/model-defense-cases.json) · [Runnable stale-room and export challenge](TEAM_REVIEW.md#trust-run-a-fresh-case-and-challenge-an-assumption) · [Staff override browser receipt](../docs/criterion10-working-application.txt)

Run the first three pairs after creating the synthetic fixture in the team guide:

```text
python .local/team-review-case/manage.py shell -c "exec(open('web/scripts/verify_model_defense_cases.py').read())"
```

## What we say if asked whether rules can do the job

### Three inputs versus ten on earlier terms

The [input-set decision](INPUT_SET_DECISION.md) puts whole-term transfer,
paired allocation outcomes and the next release decision side by side.

In a matched five-fold test across 930 earlier-term requests, the three-input
tree matched 631 labels (67.8%, balanced accuracy 54.9%). The ten-input tree
matched 628 (67.5%, balanced accuracy 54.2%). Both used the same student-grouped
folds, fold-local encoding and tree settings. The script reads no Fall cases.
The paired difference was +0.32 percentage points (three minus ten), with a
student-bootstrap 95% interval from -2.30 to +2.88 points.
**Decision for the next ML release: the three-input tree becomes the default.** It needs seven fewer inputs,
with no clear category-agreement advantage for the ten-input tree on earlier
terms. On Fall, the previously inspected comparison found 158 supported
requests for each tree, a smaller occupancy gap for three inputs (28.01 vs.
28.68 pp), and fewer exact department CRN matches (91 vs. 101).

Run the prospective comparison with the same downstream allocator and safety
checks. Apply the course-access-first decision rule, then compare balance and
report preference and exact-CRN trade-offs. Include the standalone policy as the
operational comparator. Among tree arms that pass the safety checks, revert to
ten inputs if the three-input tree supports fewer requests, or the same number
with a larger occupancy gap.
The current archived walkthrough continues to use the frozen ten-input artifact
so the reported Fall results remain reproducible.

A separate leave-one-earlier-term-out check matched **601/930** labels with three
inputs and **546/930** with ten. Each fold trained on the other two earlier
terms. The three-input tree led on two terms and trailed by one match on
202620. These are category predictions on archived inputs. A matched allocator
replay on a verified earlier-term snapshot is still needed for course access
and balance.

[Aggregate training result](../docs/training-input-comparison.json) · [Reproduction script](../model/scripts/compare_training_input_sets.py)

Run with the pinned selected-release model environment and trusted private baseline
inputs:

```text
python model/scripts/compare_training_input_sets.py --baseline PRIVATE_PACKET/baseline --output NEW_RESULT.json
```

> A simple rule that assigns the first fitting seat can concentrate students in one section. That risk motivates joint allocation. A capacity policy can also allocate jointly, and our historical standalone policy supported 160 requests with a smaller occupancy gap than CAP-SIS. That makes it a credible alternative. The tree earns its place in the current supervised release by providing an inspectable recommendation and preserving more preferences in this replay. The equal-input comparison also shows a gain over a specific three-input rule. Under our access-first priorities, the standalone policy is the first replacement candidate to test on a fresh cohort.

In the same retrospective Fall cohort, the **three-input learned control tied CAP-SIS at 158 supported requests**, with a smaller occupancy gap (**28.01 vs. 28.68 pp**) and fewer exact department section matches (**91 vs. 101**). The **standalone capacity policy** supported **160**, with **24.73 pp** imbalance and **90** exact matches. The results support testing simpler approaches and do not settle whether all ten inputs are needed or whether ML is required to allocate seats safely. [All controls side by side](TEAM_REVIEW.md#would-a-simpler-method-be-enough)
