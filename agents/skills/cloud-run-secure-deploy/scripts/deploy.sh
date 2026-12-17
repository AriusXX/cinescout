#!/usr/bin/env bash
# Build the app container with Cloud Build and deploy it to Cloud Run.
# API keys are stored in Secret Manager and injected as env vars at runtime,
# so they never appear in source, the image, git, or the deploy command.
# Run from the final/ directory.
set -euo pipefail

SERVICE="${SERVICE:-final}"
REGION="${REGION:-us-west1}"
REPO="${REPO:-final-repo}"
SECRET_VARS="${SECRET_VARS:-GEMINI_API_KEY TMDB_API_KEY}"
PLAIN_ENV="${PLAIN_ENV:-}"
ROTATE="${ROTATE:-0}"
USE_FIRESTORE="${USE_FIRESTORE:-0}"

step() { printf '\n==> %s\n' "$*"; }

# ---------------------------------------------------------------- pre-flight
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
if [ -z "$PROJECT_ID" ]; then
  echo "No GCP project set. Run: gcloud config set project <project-id>" >&2
  exit 1
fi
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
RUNTIME_SA="${RUNTIME_SA:-${PROJECT_NUMBER}-compute@developer.gserviceaccount.com}"
TAG="$(date +%Y%m%d-%H%M%S)"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}:${TAG}"

[ -f Dockerfile ] || { echo "No Dockerfile here. Run this from final/." >&2; exit 1; }

IN_GIT=0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 && IN_GIT=1

if [ -f .env ]; then
  if [ "$IN_GIT" = 1 ] && ! git check-ignore -q .env; then
    echo "STOP: .env is not git-ignored. Add it to .gitignore before deploying." >&2
    exit 1
  fi
  set -a; . ./.env; set +a
fi

# Make sure no key value has leaked into a tracked file.
if [ "$IN_GIT" = 1 ]; then
  for VAR in $SECRET_VARS; do
    VALUE="${!VAR:-}"
    if [ -n "$VALUE" ] && git grep -qF -- "$VALUE"; then
      echo "STOP: the value of $VAR appears in a tracked file. Remove it and rotate the key." >&2
      exit 1
    fi
  done
fi

echo "Project:  $PROJECT_ID"
echo "Service:  $SERVICE ($REGION)"
echo "Image:    $IMAGE"
echo "Runtime SA: $RUNTIME_SA"

# ---------------------------------------------------------------- APIs
step "Enabling required APIs"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com \
  --project "$PROJECT_ID"

# ---------------------------------------------------------------- registry
step "Ensuring Artifact Registry repo '$REPO' exists"
if ! gcloud artifacts repositories describe "$REPO" --location "$REGION" \
     --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud artifacts repositories create "$REPO" --repository-format=docker \
    --location "$REGION" --project "$PROJECT_ID"
fi

# ---------------------------------------------------------------- secrets
step "Storing API keys in Secret Manager"
SET_SECRETS=""
for VAR in $SECRET_VARS; do
  NAME="$(printf '%s' "$VAR" | tr '[:upper:]_' '[:lower:]-')"
  VALUE="${!VAR:-}"
  if ! gcloud secrets describe "$NAME" --project "$PROJECT_ID" >/dev/null 2>&1; then
    if [ -z "$VALUE" ]; then
      echo "STOP: $VAR is not in .env and secret '$NAME' does not exist yet." >&2
      exit 1
    fi
    # Value goes in on stdin, so it never shows up in the process list or shell history.
    printf '%s' "$VALUE" | gcloud secrets create "$NAME" \
      --replication-policy=automatic --data-file=- --project "$PROJECT_ID"
    echo "created secret $NAME"
  elif [ "$ROTATE" = 1 ] && [ -n "$VALUE" ]; then
    printf '%s' "$VALUE" | gcloud secrets versions add "$NAME" \
      --data-file=- --project "$PROJECT_ID"
    echo "added new version of $NAME"
  else
    echo "secret $NAME already exists (set ROTATE=1 to update it)"
  fi
  gcloud secrets add-iam-policy-binding "$NAME" \
    --member="serviceAccount:${RUNTIME_SA}" \
    --role="roles/secretmanager.secretAccessor" \
    --project "$PROJECT_ID" >/dev/null
  SET_SECRETS="${SET_SECRETS:+$SET_SECRETS,}${VAR}=${NAME}:latest"
done

if [ "$USE_FIRESTORE" = 1 ]; then
  step "Granting Firestore access to the runtime service account"
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${RUNTIME_SA}" --role="roles/datastore.user" \
    --condition=None >/dev/null
fi

# ---------------------------------------------------------------- build
step "Building the container with Cloud Build"
gcloud builds submit --tag "$IMAGE" --project "$PROJECT_ID" .

# ---------------------------------------------------------------- deploy
step "Deploying to Cloud Run"
DEPLOY_ARGS=(run deploy "$SERVICE"
  --image "$IMAGE"
  --region "$REGION"
  --project "$PROJECT_ID"
  --service-account "$RUNTIME_SA"
  --allow-unauthenticated
  --set-secrets "$SET_SECRETS")
if [ -n "$PLAIN_ENV" ]; then
  DEPLOY_ARGS+=(--set-env-vars "$PLAIN_ENV")
fi
gcloud "${DEPLOY_ARGS[@]}"

# ---------------------------------------------------------------- verify
URL="$(gcloud run services describe "$SERVICE" --region "$REGION" \
  --project "$PROJECT_ID" --format='value(status.url)')"
printf '%s\n' "$URL" > project_url.txt

step "Health check"
if curl -fsS "$URL/health"; then
  echo
  echo "Deployed OK: $URL"
else
  echo "Health check failed. Check logs with:" >&2
  echo "  gcloud run services logs read $SERVICE --region $REGION --limit 50" >&2
  exit 1
fi
echo "Wrote $URL to project_url.txt - commit and push it."
