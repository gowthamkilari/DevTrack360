# Developer handover

## Responsibility allocation
| Wipro Elite responsibility | Project evidence |
|---|---|
| Coding and configuration | Python service, Java comparison module, environment settings, SQL schema |
| Unit testing and trial runs | Python unittest, Java checks, full HTTP workflow, actual/expected records |
| Documentation | README, source modules, test outcomes, coding notes, defect history |
| Stakeholder collaboration | Developer/reviewer handoff, query notes, updates, approval |

## Source map
- app/main.py: request contracts, HTTP endpoints, role checks and Java client.
- app/db.py: relational tables, foreign keys, transaction boundaries.
- app/workflow.py: pure state transitions, closure rule and priority sorting.
- java/TrialRunner.java: HTTP server, exact comparison, request parsing and test harness.
- app/dashboard.html: same-origin client, safe text rendering.
- tests/: unit/integration tests and negative cases.

## Data model
tasks 1:N cases 1:N runs; tasks 1:N notes and events.
Runs carry the task version so a fresh test cycle cannot reuse old results. Case names are unique per task. Status updates check their expected version. Writes use parameterized queries and BEGIN IMMEDIATE.

## Test case template
ID | Task | Preconditions | Test steps | Expected result | Actual result | PASS/FAIL | Defect reference
- TC-01: Developer creates valid task; expected 201 and status todo.
- TC-02: Attempt todo → done; expected rejection.
- TC-03: Submit actual 109 for expected 110; expected FAIL persisted.
- TC-04: Retest with 110; expected PASS persisted alongside prior failure.
- TC-05: Reviewer closes after all cases pass and coding note exists; expected done.
- TC-06: Rework and return to testing; prior results cannot authorize closure.
- TC-07: Java service unavailable; expected 503 with no fabricated trial result.
- TC-08: Anonymous request; expected 401.
See actual automated verification output in python-test-results.txt and java-test-results.txt.

## Interview preparation
Personally run the application and tests; be able to explain why a pure rule is unit-tested separately from the API, how a parameterized query avoids SQL injection, how versions protect updates, and the difference between a trial-result comparator and a unit-test engine. Disclose AI assistance accurately. Do not claim a hosted deployment or professional software employment.
