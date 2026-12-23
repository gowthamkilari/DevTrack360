# DevTrack 360
Development and quality workflow lab | Portfolio of Gowtham Kilari

## Problem
Small development teams can lose the relationship between assigned work, coding notes, actual test outcomes and review approvals when those records are kept separately.

## Solution
DevTrack links development tasks to their test cases, trial results, defect/query notes and status history. A reviewer can close a task only after coding details are documented and every test case passes in the current testing cycle.

## Architecture
- Browser dashboard and OpenAPI docs → Python FastAPI task service.
- Python workflow rules and SQLite repository handle task states, priority, validation, history and transactions.
- Separate Java 21 trial service compares expected and actual output independently over HTTP.
- Python sends a shared internal key to Java; browser users use developer or reviewer bearer tokens.
- Java reports exact string comparisons, **not arbitrary code execution**. The developer enters the observed result after running the code under test. Python and Java application tests themselves run automatically.

## Run
Prerequisites: Python 3.12+, Java 21 JDK (check `java --version`), an internet connection for initial Python package installation. No database server is required.

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/start.py
```
Open http://127.0.0.1:8000. Copy the generated developer/reviewer tokens from the terminal. They are regenerated on restart unless set as environment variables. Press Ctrl+C to stop. Interactive REST API documentation: http://127.0.0.1:8000/docs. The database persists in data/devtrack.sqlite; set DEVTRACK_DB to use a different path.

## Demonstrate the workflow
1. Load the dashboard with the developer token and create a task (e.g., Validate order total).
2. Move it to coding. Add a code note describing the module modified and a test case expected result of 110.
3. Move it to testing. Run the relevant code separately and enter the observed result (try 109, then 110). Inspect the failed and passed results in task details.
4. Add query/update/defect notes as needed; return to coding if rework is required. A new testing cycle requires fresh trials.
5. Replace the token with the reviewer token, load the task, and move it to done. Closing fails until every case passes and a coding note exists.

## Automated verification
```bash
python -m unittest discover -s tests -v
java java/TrialRunner.java --test
```
Python tests launch an actual Java HTTP process and isolated temporary SQLite databases. Test output captured at packaging is in docs/. Java checks execute with Java source-file launch; no Maven or external Java libraries are needed. The read-only GitHub Actions workflow automatically verifies code on push and pull requests. The [successful CI run #2](https://github.com/gowthamkilari/DevTrack360/actions/runs/51389195852) completed on 23 December 2026, running 23 Python tests and 8 Java unit checks.

## Limitations
This is an original AI-assisted portfolio lab with synthetic example data, not professional development employment or a production system. The app runs locally on loopback by design. The access tokens represent two demo roles, rather than real multi-user accounts. SQLite serializes writes and supports local concurrency; scaling to multiple instances needs a shared database, identity provider, TLS, service discovery and operational monitoring. There is no cloud deployment or performance benchmark. The HTML dashboard is supplied but not independently browser-automated.
