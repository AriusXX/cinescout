---
name: cloud-run-secure-deploy
description: Builds the app's container with Cloud Build and deploys it to Cloud Run, storing every API key in Google Cloud Secret Manager and injecting it as an environment variable at runtime. Use whenever the user asks to deploy, redeploy, ship, or publish the app to Cloud Run, or to update its API keys.
---

# Cloud Run secure deploy

Deploys the containerized web app in the `final/` directory to Cloud Run so that
**no API key ever appears in source code, the Dockerfile, the image, git history,
or the chat transcript.** Keys live in Secret Manager and Cloud Run exposes them
to the container as ordinary environment variables (`os.environ["GEMINI_API_KEY"]`).

## Rules (never break these)

1. Never paste, print, `echo`, or log an API key value. Never ask the user to type a key into chat.
2. Keys come only from `final/.env` (git-ignored) on the first deploy, and from Secret Manager after that.
3. Never write a key into the Dockerfile, `requirements.txt`, source files, `--set-env-vars`, or a commit.
4. Only non-secret settings (like the model name) may go in `--set-env-vars`.
5. If `.env` is not git-ignored, or a key value is found in a tracked file, STOP and tell the user.

## Inputs

| Variable | Default | Meaning |
|---|---|---|
| `SERVICE` | `final` | Cloud Run service name |
| `REGION` | `us-west1` | Region for Cloud Run and Artifact Registry |
| `REPO` | `final-repo` | Artifact Registry Docker repository |
| `SECRET_VARS` | `GEMINI_API_KEY TMDB_API_KEY` | Env vars to store as secrets (space separated) |
| `PLAIN_ENV` | empty | Non-secret env vars, e.g. `GEMINI_MODEL=gemini-2.5-flash` |
| `ROTATE` | `0` | Set to `1` to push new key values from `.env` as new secret versions |
| `USE_FIRESTORE` | `0` | Set to `1` to give the runtime service account Firestore access |

A secret's name is its env var lowercased with `_` → `-` (`GEMINI_API_KEY` → `gemini-api-key`).

## Steps

1. **Pre-flight.** Run `gcloud config get-value project` and `gcloud auth list`. If no project or
   account is set, stop and ask the user to run `gcloud auth login` and `gcloud config set project <id>`.
2. **Check the app.** Confirm `final/Dockerfile` exists, the container listens on `$PORT`, and the
   app reads every key in `SECRET_VARS` from `os.environ` (grep for each name). Run the test suite
   (`python -m pytest -q` in `final/`) if one exists; do not deploy if tests fail.
3. **Run the deploy script** from the `final/` directory:
   ```bash
   bash .agents/skills/cloud-run-secure-deploy/scripts/deploy.sh
   ```
   Pass inputs as env vars in front of the command, for example
   `PLAIN_ENV="GEMINI_MODEL=gemini-2.5-flash" bash .agents/skills/...`.
   The script does, in order:
   - refuses to run if `.env` is tracked by git or a key value appears in a tracked file
   - enables the Run, Cloud Build, Artifact Registry and Secret Manager APIs
   - creates the Artifact Registry repo if missing
   - creates each secret from `.env` if missing (value piped on stdin, never on the command line)
   - grants the Cloud Run runtime service account `roles/secretmanager.secretAccessor` on each secret
   - builds the image remotely with `gcloud builds submit`
   - deploys with `gcloud run deploy ... --set-secrets VAR=secret-name:latest`
   - writes the service URL to `final/project_url.txt` and checks `GET /health`
4. **Verify.** Run `gcloud run services describe final --region <region> --format=yaml(spec.template.spec.containers[0].env)`
   and show the user that each key is a `secretKeyRef`, not a plain value.
5. **Report.** Tell the user the service URL, the image tag that was deployed, and remind them to
   commit `final/project_url.txt`.

## Alternative: `--set-env-vars`

The course also allows passing keys directly with `--set-env-vars`. Use that only if the user
explicitly asks, and even then read the values from `.env` inside a shell variable rather than
typing them out. Secret Manager is the default because the key then never shows up in
`gcloud run services describe` output or in the Cloud Console's revision details.

## Troubleshooting

- `PERMISSION_DENIED` during `gcloud builds submit`: the build service account needs
  `roles/artifactregistry.writer` and `roles/logging.logWriter`. Show the user the exact
  `gcloud projects add-iam-policy-binding` command and ask before running it.
- Container fails to start: run `gcloud run services logs read final --region <region> --limit 50`
  and look for a missing env var or the app not binding to `$PORT`.
- `Secret ... not found or has no versions`: the key was missing from `.env` on the first deploy.
