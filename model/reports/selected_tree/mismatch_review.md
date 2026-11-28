# Development mismatch review

The review compares the 300 held-out predictions that differ from the
department's recorded decision. The private records link the grouped predictions
to the historical decisions, the enrollment export, and the source audit.

| Question | Cases | Initial finding |
| --- | ---: | --- |
| Did the student get the course? | 23 | All 16 recorded department rejections linked to archive rows. Of the seven requests the department granted and the tree predicted would be rejected, four had the exact recorded CRN in the enrollment export. The other three still need corroboration. |
| Could the student get the requested section? | 137 | 42 cases could be replayed using historical final enrollment. The balance-protected replay selected three switches while preserving course access and the department's balance in every course. There were 95 cases with gaps or conflicts and 39 eligible cases that the protected replay left in the department's section. |
| Did the tree match another placement detail? | 140 | 66 disagreements were about which existing section to give. The other 74 involved a newly opened section on one side. Review exact CRNs and the timing of section openings. |

For the last group, the exact action pairs were:

| Department decision | Tree prediction | Cases |
| --- | --- | ---: |
| Requested section | Another section | 66 |
| Requested section | New section | 8 |
| Another section | New section | 5 |
| New section | Requested section | 47 |
| New section | Another section | 14 |

Of the 300 cases, 46 carry an existing source label flag. A flagged case needs
stronger evidence before its target changes. The three balance-protected
switches support the allocation rule in the retrospective replay. The
department's original outcome remains the target for decision prediction.
The review did not change labels or tree weights or score a final test term.
