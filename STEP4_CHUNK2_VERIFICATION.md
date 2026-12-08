# Step 4, chunk 2: independent draft question editor

Implemented December 8, 2026. Release `2026-12-08.1`; not deployed to W3.

The editor updates or adds a question to an existing private draft. It edits text, domain/topic, choices, answer type/key, and explanation. Source IDs and provenance are retained for existing questions; new questions receive server-generated IDs. Draft storage and validation can be called without the editor or an HTTP request. Imports remain usable independently.

Original imported banks remain untouched. A separate table stores the current edited bank. Existing chunk-one databases are upgraded additively at startup. Re-imports retain edits; revision checking prevents stale forms or repeated submissions from overwriting/duplicating saved work. Live student quizzes remain file-catalog based.

## Validation

- 38 backend tests passed: editor, importer, application, catalog, and grading suites.
- New coverage: editing preserves the source import and unrelated questions; grades, receipts, catalog, and 80% threshold are unchanged; edits persist after app recreation; identical re-import reopens edited content; stale saves/retries return 409 without writing; invalid forms preserve text and stored data; adding multi-answer questions, converting to true/false, and removing unused choices; authentication/CSRF/escaping; standalone storage and migration from the chunk-one table layout.
- Browser: signed into an isolated local database containing the 21-question Domain 3 draft. Expanded a question with Enter, opened its editor, removed its correct answer to trigger validation, restored the answer, saved an explanation change, and confirmed it in the draft. Restored the source explanation afterward. Inspected native labels, choices/checkboxes, error feedback, confirmation, and editor layout.
- Live JAWS review and hosted W3 persistence checks remain pending. The preview is temporary test data, not the student's production database.

## User walkthrough

Open the instructor draft list, choose Domain 3, expand a question, then choose Edit question. Try a small explanation edit and save, reopen it, and verify the change. Try saving with no correct answer, correct the validation error, and save again. Add a practice question with two choices. Confirm the seven source review flags remain until explicitly resolved. Saving a question is not factual approval or publication.
