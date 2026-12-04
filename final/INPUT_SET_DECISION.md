# Three inputs or ten?

**Decision: the three-input tree becomes the default model from the next
release.** It replaces the ten-input tree unless the first prospective trial
shows it is worse on course access or room balance. The ten-input tree stays
in the current archived walkthrough so the reported Fall results remain
reproducible. The additional seven inputs improved
preferred-section outcomes in one retrospective replay. The three-input
candidate matched overall course access, produced a smaller occupancy gap,
and transferred better across the earlier terms in the classification test.

## Same learners, different inputs

We compared the same tree recipe, held-out cases and fold-local preprocessing
with three and ten inputs. The three-input set uses requested-section room
vacancies at opening, course-wide room shortfall and the number of alternatives
that fit the timetable. The wider set adds major, class standing and five
submission and course-competition signals. Staff eligibility and downstream
timetable and shared-capacity checks are separate from the model features.

| Earlier-term test | Three inputs | Ten inputs |
|---|---:|---:|
| Five student-grouped folds | 631/930 (67.8%) | 628/930 (67.5%) |
| Hold out 202520 | 115/182 | 105/182 |
| Hold out 202610 | 297/463 | 251/463 |
| Hold out 202620 | 189/285 | 190/285 |
| **Whole-term holdouts combined** | **601/930 (64.6%)** | **546/930 (58.7%)** |

The five-fold difference was **+0.32 percentage points** for three inputs,
with a paired 95% interval of **-2.30 to +2.88 points**. Whole-term holdouts
expose transfer to a different cohort and need to be read term by term. Both
tests use earlier terms only. [Results and input hashes](../docs/training-input-comparison.json)

## Same Fall requests, same allocator

| Paired outcome on 188 requests | Three inputs | Ten inputs | What changes |
|---|---:|---:|---|
| Course supported | **158** | **158** | 157 shared, one unique to each arm |
| New section proposals | 150 | 150 | Eight existing registrations confirmed in each arm |
| Unresolved reviews | 30 | 30 | Same aggregate staff queue size |
| Average room occupancy gap, lower is better | **28.01 pp** | 28.68 pp | Three-input plan was 0.67 pp more even |
| Preferred section | 101 | **114** | Ten-input plan preserved 13 more preferences |
| Exact department CRN | 91 | **101** | Ten-input plan matched 10 more CRNs |
| Added physical-capacity violations or known timetable clashes | **0** | **0** | Both passed the recorded checks |

The paired student-cluster interval for three minus ten was **-1.59 to +1.57
points** on course access. The preference difference was **-6.91 points**
with a 95% interval of **-10.50 to -3.47**. This is the strongest observed
benefit of the seven extra inputs: more requests stayed in a preferred
section on this archive. The access interval leaves room for a future gain or
loss. [Original paired solve](../experiments/model-studies/Retrospective%20capacity%20diagnostics/input-control.json) · [Paired outcome counts](../docs/paired-input-outcomes.json)

## Release decision

Our acceptance rule ranks course access first and room balance second, and
keeps the simpler option when results are equal. The seven extra inputs
improved neither: course access tied on Fall and balance was better with three
inputs. On the earlier terms, three inputs matched ten in cross-validation and
did better when each term was held out (601 vs 546 of 930). So the three-input tree becomes the default from the next
release. We accept the cost: the ten-input tree honored 13 more requests for a
preferred section on Fall, and that difference will be reported with every
result.

The first release with the new default runs as a trial on the next authorized
snapshot, with the same eligible requests, timetable evidence, verified shared
capacity and hard checks for all arms. An arm must pass those checks to be considered for
release. Among eligible tree arms, we switch back to ten inputs if the three-input
tree supports fewer requests, or supports the same number with a larger occupancy gap. The standalone capacity policy runs in the
same trial; if it leads on access and balance and passes the safety checks, it
is considered before either tree. The 202620
archive has room and timetable records, but the capacity inventory labels all
181 section rows as historical and unverified at request time. The earlier
term result therefore establishes classification transfer. Matched course
access and balance still need a verified replay. [Acceptance rule](../docs/application-success-criteria.txt) · [Prospective protocol](PROSPECTIVE_COMPARISON.md)

## Reproduce

Use the [training comparison](MODEL_DEFENSE.md#three-inputs-versus-ten-on-earlier-terms)
for the earlier-term result. The normalized Fall report links the original
paired solve. With the authorized private request-level comparator trace,
run the following to regenerate the paired preference and access counts.
The command emits aggregates only.

```text
python scripts/compare_paired_input_outcomes.py PRIVATE_TRACE.json NEW_REPORT.json
```
