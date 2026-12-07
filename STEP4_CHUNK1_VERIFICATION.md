# Step 4, chunk 1: JSON imports into private drafts

Implemented December 7, 2026. Release `2026-12-07.2`; W3 deployment pending.

Instructors can navigate from the gradebook to a draft list, import an existing-generator JSON bank, and review its questions, choices, correct answers, and explanations. Native labeled inputs, selects, file upload, and disclosure controls work without JavaScript. Invalid imports display an error heading and retain the entered metadata. Identical imports reopen an existing draft.

Drafts are stored in a separate table in the private application database. Student catalog and attempt routes continue to use only the published file-based catalog. This chunk has no editing or publishing controls.

## Completed checks

- All 32 backend tests passed (`python -m unittest test_drafts test_application test_catalog test_server`).
- Import tests cover authentication and CSRF, BOM encoding, invalid JSON and Unicode, duplicate JSON keys, excessive nesting, metadata and answer-key errors, request/file limits, HTML escaping, duplicate uploads, changed imports, persistence across application recreation, and draft isolation from student routes.
- Existing grades, receipts, live catalog, and 80% threshold remain unchanged in regression checks.
- In the in-app browser, signed into an isolated temporary local database, navigated from gradebook to import, uploaded the existing 50-question Domain 1 bank, confirmed the saved review and draft list, and expanded a question with Enter to inspect its choices and answer key.
- An invalid bank upload displayed the error section and preserved the entered title and category.
- Inspected the review layout and visible keyboard focus. This is not a substitute for JAWS testing.

## Next verification

With JAWS, open **Manage quiz drafts and import JSON**, import a bank, check error announcements and saved-review navigation, and expand the question disclosures. After W3 deployment, verify draft persistence after reload/restart and confirm student quizzes still work. Do not publish the spreadsheet questions without reviewing their answers; spreadsheet import is not part of this chunk.
