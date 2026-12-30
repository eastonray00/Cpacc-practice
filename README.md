# CPACC quiz and instructor gradebook

For browser-based development from another computer, see [Cloud development](CLOUD_DEVELOPMENT.md). The original browser-only prototype remains in `json-practice/` as a reference. Integrated practice quizzes use the server-owned `question_banks/` files and save results through the Python application.

The quiz now runs through Flask, using the W3Schools Python + SQL template's database configuration. New attempts still require **80%** to pass. The original grading, immutable completion records, JSON/printable receipts, shuffling, keyboard shortcuts, retries, domain scores, and advisory two-hour timer are retained.

## Local setup

Python 3.10+ is required. From this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py set-instructor --username instructor
.\.venv\Scripts\python.exe server.py
```

If `python` is the unavailable Windows Store alias on this computer, use the bundled Python to create the virtual environment:

```powershell
& "$env:USERPROFILE\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" -m venv .venv
```

Open http://127.0.0.1:8000 for the quiz or http://127.0.0.1:8000/instructor for the gradebook. The local launcher allows cookies on HTTP for localhost testing. The hosted `app.py` entry point requires HTTPS cookies and defaults to port 3000. There is no default instructor password. Setup prompts for a password without displaying it; only its hash is stored. Credentials can be set later if only the student quiz is needed initially.

## Existing results

The old `data/results.sqlite3` file is preserved. The new default location is `w3s-dynamic-storage/database.db`, overridden by the host's `SQLITE_PATH`. Import existing results once before switching students to the new application:

```powershell
.\.venv\Scripts\python.exe manage.py import-records data/results.sqlite3
```

Skip this command if there is no old database. Imports preserve original IDs, thresholds, timestamps, answer snapshots, and receipts. Repeated imports skip identical records; conflicting IDs abort without overwriting data. You can also use `server.py --database data/results.sqlite3` and `manage.py --database data/results.sqlite3 set-instructor` to keep using the old file locally. Both commands must point at the same database.

## Check grades

Sign in at `/instructor`. Search a student's name or ID, choose All results/Pass/Fail, and select Search grades. Retakes appear as separate rows, newest completion first. Open a receipt for details. The CSV download exports all matching completed attempts, including other pages. Clear filters to export everything. Sign out when finished. Instructor pages use native labeled controls and semantic tables and do not require JavaScript.

The existing command-line export is also available:

```powershell
.\.venv\Scripts\python.exe server.py --export-csv results.csv
```

Receipts remain accessible to people who possess their unguessable link. The searchable gradebook and bulk CSV require instructor login. Student identity is still self-reported. These are practice-quiz results, not official CPACC certification.

## W3Schools upload

See [DEPLOYMENT.md](DEPLOYMENT.md) for files to upload, the production entry point, database configuration, instructor setup, existing-record import, and the required live persistence check.

```powershell
.\.venv\Scripts\python.exe build_deployment.py
```

This creates `dist/cpacc-w3spaces.zip` with an explicit file allowlist. No databases, credentials, tests, or original sandbox routes are included. The downloaded original `template/` remains unchanged as a reference. No batch files have been added.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
node --check quiz.js
node --check timer.js
```

Optional browser regression checks use Playwright (`node test_browser.cjs`). Set `QUIZ_PYTHON` to the project virtual environment's Python; set `QUIZ_BROWSER_CHANNEL=msedge` to use installed Edge. Tests use temporary databases. Browser tests cover the quiz, save recovery, instructor login/search/filter/export, and logout. These automated checks do not replace a direct JAWS session or the hosted restart/redeployment persistence check.

Question content remains in `CPACC_Quiz_Accessible-3.html`. Retain unique question/choice IDs and exactly one matching correct-answer text per question; restart after editing. Answers are removed from the served HTML and grading remains server-side.

## Integrated quizzes

The home page is now a quiz catalog. Domain 1 and Domain 2 practice and the original final quiz save results on the server. Domain 3 and Other / Assistive Technology are empty categories marked Coming soon. Practice/final designation is separate from category.

The catalog is configured in quiz_catalog.json. Question banks in question_banks/ are validated at startup and are never served as static files. To add a quiz before instructor upload tools are built, add a valid JSON bank and a catalog entry, then restart. Invalid data stops startup with a validation error. Do not list an empty placeholder as a published quiz.

Each new attempt captures its quiz metadata and questions. Practice questions use arrays of selected choice IDs; a multi-answer question earns one point only for the complete correct set, with no extra choices. All quizzes require 80%. Practice explanations become available after saving. The final question content and grading remain unchanged. Old final URLs, pending submissions, receipts, and stored attempts remain supported.

The instructor gradebook lists completed attempts across both quiz types. It supports filters, student history and CSV exports. Identity remains self-reported.

New attempt snapshots use a versioned envelope in the existing SQLite bank column, so no destructive database migration is needed. Older application releases cannot grade these new snapshots: finish pending attempts before any rollback and preserve the database.

## Reviewing private quiz drafts

In the gradebook, choose **Manage quiz drafts and import JSON**. Open an existing draft or choose **Import a JSON question bank**. You can add and edit questions within the draft.

1. Under **Review progress**, choose **Pending review** or **All unapproved (pending and flagged)** and apply the filter. Counts cover the entire draft. Question numbers stay the same under every filter.
2. Expand a question with Enter. Each proposed correct choice is labeled before the answer text. Check the answer and explanation against your source. Use **Edit question** to correct the key or resolve a note.
3. Choose **Approve correct answer** or **Flag for further review**. The confirmation gives the updated status and progress. Press Tab to reach the question, or the next match if the current question left the list.
4. Use **Return to pending review** to undo a decision. Content changes reset that question to pending. Saving unchanged content preserves its status.

All existing and newly imported questions start pending. Notes in source files, including the Domain 3 review warnings, remain part of the explanation and do not count as instructor decisions. Importing the same bank again with identical metadata reopens the saved draft.

An approval records an instructor's judgment. The app does not independently verify factual accuracy or publish drafts. The student catalog, grades and 80% threshold are unaffected.
