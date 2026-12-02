# Fall 2026–2027 walkthrough

Create the Fall 2026–2027 semester in local CAP-SIS on port 8000. Sync RESIS,
preview the student form, connect the Google deployment, and upload the room
limits. The HTML file is a read-only preview with the
demo course catalog.

Download a fresh deployment ZIP from the semester's Google form controls.
CAP-SIS generates its private pairing file for that semester.

The archived form requests, filtered student registrations, individual schedule
corrections, and prepared Selected 10 replay contain student-level records.
Use the private walkthrough copies for those steps. The local replay reads
`.local/fall-demo-pr70.json` from the verified PR70 ten-input Fall run on
model commit `6043ccc73be343a4e07f67b7217c367b66167574`. The website scores the frozen tree and displays the
paired allocator proposals for this archived cohort.


Cross-listed sections share physical places for the same room and meeting time.
The available balance is verified room capacity minus combined starting enrollment
and new agreements. Thus 25 + 10 in a 40-seat room leaves 5; 25 + 8 leaves 7.
An agreement in either course reduces both sections' shared availability by one.
The walkthrough simulates starting enrollment by capping historical counts at
published limits while retaining underfilled counts. Live imports use actual
reported enrollment. Use verified room limits; 40 is only an example. No room or
registration workbook needs to be changed to enforce this rule.
