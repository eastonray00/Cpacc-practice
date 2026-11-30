# Cloud development

This branch contains both applications before integration. The root is the recorded Python final quiz; `json-practice/` is the original browser-only JSON practice prototype, including its question banks and CSV sources. The prototype does not yet record student attempts. The final quiz keeps its 80% threshold.

## Start in GitHub Codespaces

Select the `cloud-development` branch on GitHub, then Code > Codespaces > Create codespace on cloud-development. The dev container installs Python dependencies in the cloud. No local Python installation is required.

In the Codespaces terminal, run:

```sh
export PUBLIC_ORIGIN="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
python server.py --host 0.0.0.0
```

Open port 8000 using the Ports panel. Keep forwarded ports private. The public-origin setting permits requests from that specific Codespaces preview URL.

To configure an instructor for this development database, use a second terminal:

```sh
python manage.py set-instructor --username instructor
```

Use dummy students and development credentials. Production records and credentials are not copied to GitHub or Codespaces.

To preview the separate JSON prototype, run in another terminal:

```sh
python -m http.server 8001 --directory json-practice
```

Open port 8001 and choose `CPACC_Quiz_Accessible-3.html`.

## Verify and save changes

```sh
python -m unittest -v test_server.py test_application.py
python build_deployment.py
git status
```

Commit and push source changes to preserve them across development environments. Codespaces availability and usage depend on the GitHub account. Creating this configuration does not start a codespace.

W3 remains the student-facing host. This branch does not itself deploy changes to W3. Build the deployment zip when ready; its existing allowlist excludes the standalone practice prototype until integration is implemented.

## Agreed integration direction

- Keep the existing final quiz and its 80% pass criterion.
- Import JSON practice banks into the Python application, preserving stable IDs.
- Add server-side exact-set grading for multiple-answer questions.
- Record both practice and final attempts in the instructor gradebook, with quiz identity and version.
- Preserve historical attempts and receipts during database changes.
- Add accessible quiz selection, instructor import/preview, and practice explanations.
- Decide whether instructor email notifications and student sign-in are needed.

The supplied domain 1 schema has an over-escaped question-ID pattern. Correct it as part of import validation work; the source is preserved here unchanged.
