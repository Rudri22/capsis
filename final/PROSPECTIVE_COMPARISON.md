# Prospective comparison with the standalone capacity rule

Record this protocol before viewing outcomes for a new department cohort. Use the first subsequent term with a complete authorized intake and decision-time snapshot that the team has never scored or inspected for model development. Fall and the previously reviewed Spring dry run are historical evidence.

## Freeze the two systems

Use source commit `619ccc502d292ae8df1dd763d41ac8265e7c45b9` for both methods. CAP-SIS uses the frozen ten-input PR70 tree with fitted SHA-256 `6145dfbcc06f988e9af6a37c3e5d97b539b4f4381aeba0973667b032d031b462` and the classification-preserving allocator. The standalone policy uses the shared website feasibility checks and directly assigns its capacity-checked choices without calling the allocator. Record the environment, both source versions, the solver settings, and any time limits in the run receipt. [CAP-SIS release](../docs/model-release-pr70.md) · [Standalone rule specification](../docs/standalone-rule-baseline-protocol.txt)

## Run on the same evidence

1. After intake closes and before staff placements or overrides, save and hash the requests, section preferences, registration and timetable snapshot, confirmed physical room limits, shared-room mappings, and priority evidence. Include every eligible request. Record duplicates and already-registered requests using the same definitions for both methods. Keep unverifiable cases in the cohort as unresolved.
2. Run both methods offline on isolated copies of that snapshot. Use the frozen website adapter and standalone runner, as exercised in the historical comparison. Record outputs and timestamps before opening department decision labels. Retain solver status and audit every proposed section against verified individual and shared capacity, the existing timetable, and the student's other proposals. [Historical reproduction instructions](../docs/reviewer-reproduction.txt)
3. Report in this order. First compare **new feasible course proposals**, **existing-registration confirmations**, and **unresolved cases** with denominators, paired differences, and a student-cluster interval for course access. Then compare the **average gap between the fullest and emptiest physical room occupancy across the same eligible multi-section courses**, with course count and exclusions. Finally compare **explicit preferences honored** and **exact department CRNs**. Count flexible requests separately. Report known schedule conflicts and new physical-capacity violations for each method.
4. Compare with the department's eventual decisions only when authorized, on the same requests. Report the coverage of decision labels and disclose if staff saw either system's output before making those decisions. If the labels are unavailable, publish feasibility and access results with no agreement score. Publish aggregate results for both arms and retain private records separately.

This compares two complete decision-support methods. The separate equal-input experiment is the comparison that isolates learning most directly. [Model defense and controlled cases](MODEL_DEFENSE.md)
