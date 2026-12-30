# Continue CPACC development in GitHub Codespaces

[Open the CPACC Codespace on cloud-development](https://codespaces.new/eastonray00/Cpacc-practice/tree/cloud-development?quickstart=1). Sign in to GitHub and choose **Resume this codespace** if available. If there is no matching workspace, choose **Create codespace**. The development container installs Python dependencies. You can also [list all your Codespaces](https://github.com/codespaces).

## Check the branch before starting

From the repository root in the Codespaces terminal, run these commands.

```sh
git status -sb
git log -1 --oneline
```

If the branch is `cloud-development` and there are no local changes or unpushed commits, update it with `git pull --ff-only`. If you see unfinished work, preserve it before switching branches or updating. A new codespace only has the files pushed to GitHub.

## Start the integrated quiz

Port **8000**, labeled **Recorded final quiz**, serves the practice quizzes, final quiz, gradebook, importer, editor and question reviews. Port 8001 is for the old standalone prototype.

Run both commands in the same terminal each time you start the development server.

```sh
export PUBLIC_ORIGIN="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
python server.py --host 0.0.0.0
```

Open the forwarded address for port 8000 in the **Ports** panel. Keep it private. The home page should say **Choose a quiz**. Open `/api/config` on the preview address to check the running version and the 80% passing threshold. Press Ctrl+C in the server terminal to stop it.

## Test private drafts

W3 hosts the live quiz and student records. The codespace uses its own SQLite database, normally `w3s-dynamic-storage/database.db`. Use fictional students and a separate test password. Keep live records, passwords and environment files out of the codespace. Git does not save the development database or its drafts.

For a new development database, open a second terminal and run the following command once. Repeating it replaces the test login and ends its sessions.

```sh
python manage.py set-instructor --username instructor
```

Enter a test password of at least 12 characters twice. The terminal hides the input.

1. In the preview, choose **Instructor gradebook** and sign in as `instructor`.
2. Choose **Manage quiz drafts and import JSON**. Open an existing test draft or choose **Import a JSON question bank**.
3. For a new sample, download [import_candidates/domain3Quiz1.json](import_candidates/domain3Quiz1.json) from GitHub to the computer running your browser. The upload dialog reads files on that computer.
4. Enter **Domain 3 Quiz 1**, select **CPACC Domain 3** and **Practice**, choose the downloaded file, then select **Validate and save draft**.
5. Find **Review progress** by heading. A new import has 21 pending questions. Expand a question with Enter and check the proposed answer. See the [review walkthrough](STEP4_CHUNK3_VERIFICATION.md) for keyboard checks.

## Save code before switching computers

Run the full test suite and review your changes.

```sh
python -m unittest discover -v
git status -sb
git diff
```

Stage the intended source files in **Source Control**, commit them with a short message and push to `cloud-development`. Confirm the commit appears on [the GitHub branch](https://github.com/eastonray00/Cpacc-practice/tree/cloud-development). Pushing code leaves W3 unchanged. See [deployment instructions](DEPLOYMENT.md) when ready to update W3.
