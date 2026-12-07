# Step 3: instructor tracking

Implemented December 7, 2026; prepared server version `2026-12-07.1`.

- Combined quiz, category, practice/final, outcome, and student search filters.
- Exact, case-sensitive student-ID history across quizzes and retakes, with filters and pagination.
- Matching CSV exports across every page; quiz ID, title, category, and kind included in browser and CLI exports.
- Historical quiz options and legacy final-quiz metadata fallback, without changing saved receipts or database schema.
- Native labeled form controls, semantic tables, descriptive history links, and an appropriate history page title. No JavaScript is required for instructor filtering.

Verification: 27 backend tests passed. Added coverage combines filters, distinguishes similar IDs, checks retakes/name changes and authentication, verifies filtered pagination and full CSV exports, includes retired quizzes and old receipts, and checks formula escaping and unchanged stored receipts. Existing 80% grading and receipt tests also pass.

The package includes the previously added sign-in recovery help. W3 deployment completed December 7, 2026. The user's JAWS walkthrough of the new instructor controls remains pending. No production database was used during these tests. The optional Playwright suite was not run because Playwright is not installed in this checkout.

Hosted verification: `/api/config` reports `2026-12-07.1` with `passPercent: 80`. The existing December 1 dummy receipt remains available with its original 1/16 score. Signed-out student-history and CSV requests redirect to instructor sign-in, which displays the recovery help. Authenticated hosted filters/history/export still require a sign-in walkthrough.
