# Step 2: integrated quizzes

Implemented and verified December 1, 2026 in GitHub Codespaces on cloud-development. Not deployed to W3.

## Delivered

- Student catalog with Domain 1 (50 questions), Domain 2 (16), and the unchanged 100-question final bank.
- Domain 3 and Other / Assistive Technology placeholders with no start links. Category and practice/final designation are separate.
- Server-owned JSON validation, stable IDs, single/multiple-answer rendering, exact-set grading, 80% passing, and saved practice/final attempts.
- Versioned attempt snapshots preserve metadata and answer keys at start; legacy attempts and receipts still work without changing database columns.
- Practice answer explanations appear after successful saving. Answer keys and explanations are excluded from start responses and static routes.
- Quiz names/types appear in receipts and current gradebook rows. Detailed instructor filters and histories remain stage 3.
- Pending saves are scoped to each quiz; old final pending saves remain supported.
- Deployment builder includes the new server module, catalog, banks, and templates.

## Verification

- All 23 Python tests passed, including validation failures, exact/subset/superset answers, 39/50 fail and 40/50 pass, unanswered questions, duplicate retries, metadata/version consistency, snapshot changes, and legacy receipt compatibility.
- Browser: Domain 1 saved 2/50 when two single answers were correct and the select-all answer was incomplete. Expanded review showed selected choices, correct choices, and explanation.
- Browser: final quiz saved 1/100 and retained the 80% threshold with no practice review.
- Browser: Domain 2 saved 1/16 after a deliberate cloud server stop/restart, retaining the same attempt ID.
- Browser: a second failed Domain 2 submission survived page reload; Retry saving recovered and saved 0/16.
- Switched between completed practice and final quizzes without carrying over answers. Catalog placeholders and accessible labels/focus were inspected.
- No JavaScript errors reported by the inspected browser tab.
- Deployment zip extracted into a fresh temporary directory and loaded all three quizzes successfully; no database, credentials, or standalone prototype was packaged.
- git diff --check passed.

## Limits / next checkpoint

Direct JAWS acceptance testing remains to be done with the user. The optional Node/Playwright test script was updated for the catalog URL but not executed here (Node is not installed in this dev container); browser checks above used the live cloud preview. Instructor import/authoring and email notifications are not part of step 2. No production student data or W3 files changed.

The test for W3 proxy origin now explicitly sets its expected origin, so the Codespaces preview environment does not change the test's meaning.

# W3 hosted verification — December 1, 2026

The integrated catalog is deployed at https://deservedly-astounded-treasure.w3spaces.com/. All three quiz configuration endpoints report server version `2026-12-01.2` and an 80% passing threshold. Domain 3 and Other / Assistive Technology remain placeholders.

A browser submission for `W3-STEP2-TEST` saved Domain 2 as 1/16 (6.25%), FAIL. The separately retrieved HTML receipt and JSON receipt both confirmed the record. The practice answer review rendered after saving. Root bank JSON files, catalog JSON, and Python source returned HTTP 404. No database or environment settings were replaced. Existing instructor login and a direct JAWS walkthrough still need user verification; this check does not establish database persistence across a future host restart.

The flat-upload compatibility test brings the backend suite to 24 passing tests. Cloud compute remained stopped during deployment. The current package supports root-level bank uploads to avoid W3's disabled empty-folder operations.

