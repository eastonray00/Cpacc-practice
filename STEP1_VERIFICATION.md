# Step 1: cloud baseline verification

Verified December 1, 2026 in the 2-core GitHub Codespace miniature-halibut-r4x6wrwjr7jvhwp6g, branch cloud-development.

- Python dependencies installed by the dev container.
- All 17 tests in test_server.py and test_application.py passed in the cloud. These cover grading, instructor authentication, search/filter/CSV, receipt preservation, retries, and database restart behavior.
- Corrected the obsolete /reset test: GET is 404; POST is 405 because Flask matches the GET-only asset route. No production routing behavior changed.
- Started the recorded final quiz on port 8000 and the original JSON prototype on port 8001, using private forwarded previews.
- Browser-verified final quiz start and submit with dummy student TEST-CLOUD-20261201. Saved 1/100, FAIL at 80%, and opened its server-rendered receipt.
- Browser-verified JSON navigation, radio buttons, checkboxes, and submission: three correctly answered questions scored 3/66, displayed as 5%.
- Instructor login and gradebook were verified by automated Flask tests, not by a manual browser login. No permanent cloud instructor account was created.
- No JAWS acceptance testing performed. The JSON prototype still grades only in the browser and does not yet record attempts; that is integration work for stages 2 and 3.
- No production W3 files or student records were changed.

## Resume

Open the Codespace from GitHub > Codespaces and use CLOUD_DEVELOPMENT.md to restart both preview servers. Development data is local to this Codespace and excluded from Git. Source changes are committed and pushed.
