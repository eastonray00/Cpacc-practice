# W3Schools Spaces deployment

This application adapts the Python + SQL template to a quiz and protected gradebook. It does **not** run the template's SQL editor or reset routes. New attempts retain the agreed **80%** pass threshold. Grading and receipt fields are unchanged.

## Upload

The deployment ZIP places `domain1Quiz1.json` and `domain2Quiz1.json` at the project root, alongside `quiz_catalog.json`. This avoids W3's disabled operations on newly created empty folders. The repository keeps its banks organized under `question_banks/`; the loader also accepts the flat upload layout. Both locations remain outside the app's public static-file allowlist. Upload the files inside `templates/` to the existing W3 `templates` folder. In a Windows file picker, open the package directory first and select short filenames; a long list of full paths can be truncated.

1. Use the existing Python + SQL full-stack Space. Keep its generated `w3s-dynamic-storage` directory, `.env`, `SQLITE_PATH`, and database intact.
2. Upload the contents of `dist/cpacc-w3spaces.zip` into the Space's project root (unzip locally first if necessary). Python modules (including `drafts.py`) and `requirements.txt` belong at that root; all packaged HTML templates belong in `templates/`. The existing quiz HTML stays at the root as the question-bank source; Flask removes its answer key before serving it.
3. The supplied `app.py` replaces the starter entry point. The old sandbox `routes.py`, `sqlite.py`, and CodeMirror assets are unused; do not wire them back into the application. Do not upload the local `template/`, `.venv/`, `data/`, databases, or tests as public assets.
4. Install dependencies through the Space's package workflow, or run `python -m pip install -r requirements.txt` in its terminal. Python 3.10+ is required. `gunicorn` is installed on Linux.
5. Use the Space's runtime/start configuration. The production WSGI entry point is `app:app`; a Linux start command is `gunicorn --bind 0.0.0.0:${PORT:-3000} app:app`. If the platform is already configured to run `python app.py`, that entry point is supported too, but use Gunicorn for production where the platform allows it. The application reads `HOST`/`PORT` and always disables Flask debug mode.

The files are ready for adaptation to the provided template, but no upload or live W3Schools deployment is performed by creating the ZIP. Confirm the actual Space's startup configuration before deploying.

On the December 1, 2026 deployment, uploading modules alone left the previous Python process running. Opening `app.py` in W3's editor, updating its release marker, and choosing Save loaded the new application. Verify `/api/config` reports the intended `serverVersion`; a successful file upload alone does not prove the new backend is running. W3's single-file upload also created `app-copy.py` instead of replacing `app.py`; use the editor for the final entry-point save and verify names after uploads.

## Database and instructor setup

The app loads `w3s-dynamic-storage/.env`, honors `SQLITE_PATH`, and otherwise uses `w3s-dynamic-storage/database.db`. A relative `SQLITE_PATH` is resolved against the project root. Existing sample tables are left alone; the app adds its own tables. No reset or arbitrary SQL endpoint is provided.

The current deployment recognizes `https://deservedly-astounded-treasure.w3spaces.com` as its public origin, so browser submissions work even when the hosting proxy rewrites the internal Host header. For a different deployment address, set `PUBLIC_ORIGIN` to that exact origin (scheme and hostname, no path). Arbitrary forwarded headers and other external origins are not trusted.

Run once in the Space's terminal:

```sh
python manage.py set-instructor --username instructor
```

Enter a unique password of at least 12 characters twice. Input is hidden, and the password is stored only as a salted hash in the database. No default login is installed. The same command replaces the instructor account/password and revokes existing instructor sessions. There is one instructor account in this version. Keep the password out of uploaded code and chat messages.

The instructor sign-in page includes a "Forgot username or password?" section. It reminds users of the usual `instructor` username and provides expandable instructions for the hosting administrator to run the reset command above. This is recovery guidance, not an email reset service. The command preserves saved attempts and receipts; never use W3's Reset space or Delete space actions to recover this login.

Open `/instructor` on the hosted HTTPS site. Secure, HttpOnly, SameSite cookies protect the login session. Sessions expire after one hour, logout revokes the session, and forms include CSRF tokens. Sign-in is limited to 20 attempts per five-minute window per direct peer address. A hosting proxy may cause visitors to share that limit; forwarded headers are not trusted automatically.

A session-signing key is generated once in the database unless `SECRET_KEY` is provided through the environment. Keep this stable across workers and restarts. The app's database, credentials, environment files, source code, and original template are not exposed by its HTTP routes. Confirm that the hosting platform does not separately publish the entire source directory as static files.

## Existing quiz results

The older local application used `data/results.sqlite3`. Do not lose or overwrite it when switching to the W3Schools database. Import it into the configured database with:

```sh
python manage.py import-records /private/path/to/results.sqlite3
```

Import runs in a transaction and preserves original attempt IDs, timestamps, answers, thresholds, snapshots, and receipt contents. Repeating an identical import skips duplicates. Conflicting IDs abort the entire import rather than overwrite results. Both completed and incomplete attempts are imported; only completed attempts appear in the gradebook. The source database is opened read-only. To transfer records to Spaces, upload the source only to private storage, run the import, then remove that temporary transfer copy after verification.

## Instructor workflow

### Private JSON imports (Step 4, chunk 1)

Release `2026-12-07.2` adds **Manage quiz drafts and import JSON** to the instructor gradebook. Choose a title, category, and quiz type, then upload an existing-generator JSON bank. The form accepts UTF-8 (including BOM), at most 1 MiB, and 1–500 structurally valid questions. It reports the first validation problem and preserves metadata fields; browsers require choosing the file again after an error.

Valid uploads are stored in a new `quiz_drafts` table in the existing private SQLite database. No uploaded filename is used as a filesystem path. Identical normalized bank contents plus title/category/type reopen the same draft; changed imports create a separate draft. Existing quiz IDs are allowed because drafts cannot replace or publish anything in this chunk. Review pages expose answers only to authenticated instructors. Structural validation does not establish factual correctness.

Deployment creates the table automatically, without rewriting attempts, receipts, credentials, or the live catalog. Keep the existing database and storage directory. Include the new module and `drafts.html`, `draft_import.html`, and `draft_detail.html` templates when uploading this release. No new dependencies are required. Editing, publication, and spreadsheet import are later chunks. The 80% pass threshold is unchanged.

### Draft question editor (Step 4, chunk 2)

Release `2026-12-08.1` adds **Edit question** inside each draft question and **Add a question** on the draft review page. The form edits question text, domain/topic, single/select-all type, 2–5 choices, the answer key, and explanations/review notes. For true/false, use two choices and a single correct answer. Blank choices are omitted when saving; uncheck any removed choice. Validation failures retain entered text. Cancel returns without saving.

The importer and editor are independent interfaces sharing `drafts.py` storage and `catalog.py` validation. `draft_editor.py` owns the editing routes and form adaptation; the storage functions have no Flask dependency. Existing chunk-one `quiz_drafts` rows remain immutable. A separate `quiz_draft_edits` table holds the current edited bank, revision, and update timestamp. No manual migration or re-import is needed. Re-importing the identical original JSON and metadata reopens the current edited draft without resetting it. A stale form returns a conflict instead of overwriting a newer edit; copy any unsaved text before reopening the latest form.

Upload the complete package, including `draft_editor.py`, updated `drafts.py`, and `templates/draft_question_edit.html`. No new dependencies are required. Editing does not publish quizzes, alter receipts, or change the 80% pass threshold. Creating an entirely new empty bank, deletion/reordering, quiz metadata editing, publication, and a revision-history/restore interface are not included in this chunk. The original import remains stored for future restore support.

### Saved grades

The gradebook supports combined filters for student name/ID substring, pass/fail, quiz, category, and practice/final type. Category and quiz filters combine: selecting a Domain 1 quiz with Domain 2 returns no results. Quiz options include retired quizzes that have saved results. Older receipts without quiz metadata appear as the original final practice quiz; their stored contents are not rewritten.

Choose **View student history** beside an attempt to see all completed attempts for that exact student ID across quizzes, including retakes and name changes. IDs are case-sensitive; a shared or mistyped ID can group different people or split one student's history. Clear filters keeps the selected student; **Back to all students** returns to the full gradebook. CSV links preserve every selected filter and include all matching pages. Both browser and command-line CSV exports append `quizId`, `quizTitle`, `quizCategory`, and `quizKind` to the existing fields.

- Open `/instructor` and sign in.
- Search by student name or ID (literal substring; ordinary ASCII matching is case-insensitive). Leave the search empty to list everyone.
- Filter All results, Pass, or Fail. All completed retakes remain separate rows.
- Open a receipt for timestamps, domain scores, threshold, and a printable result.
- Download CSV exports **all matching attempts**, including pages not currently displayed. Clear filters first to export every completed result. Formula-like student entries are escaped for spreadsheet safety.
- Sign out when finished, especially on a shared computer.

The interface uses labeled native controls, headings, table captions, row/column headers, descriptive receipt links, and a skip link. Search, filtering, pagination, and export work without JavaScript. Keyboard/browser tests do not substitute for a live JAWS check; verify with JAWS in your hosting browser before student use.

## Persistence check before real student use

Submit a clearly named test student, save the receipt ID, and verify its grade in the dashboard. Restart the Space and verify the same record. Deploy an innocuous file update and verify it again. The template documents the storage location, but this project cannot establish the platform's restart/redeployment guarantees without that live check.

Back up the database with SQLite's backup mechanism or the host's supported backup tools. The template notes that terminal-created/edited files may not be backed up or synced automatically. CSV is useful for reporting but does not replace a full database backup.

Receipts remain bearer links as before: anyone who knows the unguessable URL can view that attempt. The gradebook and bulk export require instructor login. Identity is still self-reported; the record is practice-quiz evidence, not official CPACC certification or proctoring.

## Step 2 package additions

The deployment builder now includes catalog.py, quiz_catalog.json, question_banks/*.json, templates/catalog.html and templates/quiz.html. Upload the complete generated package, not only an updated app.py. The public root becomes the catalog; /CPACC_Quiz_Accessible-3.html still opens the final quiz. Do not upload the standalone json-practice reference folder to the student site, since its original JSON includes answer keys.

Step 2 was deployed to W3 on December 1, 2026; Step 3 followed on December 7, 2026. Preserve the hosted database and credentials during eventual deployment. New versioned attempt snapshots require this release or later when grading; old receipts remain readable.

On December 7, uploaded files and the entry-point save took several minutes to reach the running backend. W3 eventually replaced the old process automatically; an attempted PID-guarded stop found the old process already gone and made no change. Check the live release marker before attempting a manual restart.
