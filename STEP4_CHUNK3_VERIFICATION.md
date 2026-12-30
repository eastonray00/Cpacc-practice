# Step 4, chunk 3 — Instructor review of draft answers

Release `2026-12-30.1` on `cloud-development`. Verification used temporary local databases. W3 deployment and a JAWS walkthrough remain pending.

## Storage and safeguards

Startup adds `quiz_question_reviews` to SQLite. Each draft and question pair has its own decision, timestamp and revision. A missing decision means pending review, including for existing drafts. No re-import is needed.

The original bank, edited content and instructor decisions remain separate. A review checks both the draft revision and that question's decision revision. A stale submission returns HTTP 409 with a link to the latest draft. Content changes reset the affected question in the same transaction as the edit.

The seven review warnings in the Domain 3 source are explanation text. They remain visible for the instructor to resolve. They do not automatically set a review status. The review page suppresses the converter's generic pending notice after a decision, while the editor retains the original text.

## Checks

- Ran `python -m unittest discover` with 47 passing tests. Coverage includes stale updates, restart and re-import persistence, single and multiple correct answers, filter positions, access control and unchanged grades.
- Tested the 21-question Domain 3 draft in a local browser. Approval survived a save with unchanged multiline text. Editing the explanation reset that question to pending. Flagging and returning to pending updated the counts.
- In the pending filter, approving question 1 focused the confirmation. Tab reached question 2. Under All questions, the reviewed question stayed expanded.

## JAWS walkthrough after deployment

1. Open a private test draft. Navigate by heading to **Review progress** and check the counts.
2. Apply **Pending review**. Press Tab and expand a question with Enter. Check that JAWS reads the question number, status and each proposed correct answer.
3. Approve a test answer. Check the confirmation and press Tab to continue. Verify that the original numbering remains intact.
4. Switch to **Approved**. Edit that test question, save it and check that it moves to **Pending review**. Check the empty list and **Show all questions** link if it was the last match.
5. Flag a question. Reopen the draft and verify the decision persisted. Return it to pending. Confirm the student catalog still excludes the draft.
