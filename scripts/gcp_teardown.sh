#!/usr/bin/env bash
# Tear down the ConnectAI demo backend: Cloud Run service, GCS bucket, secrets.
# Asks for confirmation before destructive ops.

set -euo pipefail

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
step()  { printf "${GREEN}==>${NC} %s\n" "$*"; }
note()  { printf "${YELLOW}--->${NC} %s\n" "$*"; }
fatal() { printf "${RED}!!!${NC} %s\n" "$*" >&2; exit 1; }

REGION="us-central1"
SERVICE_NAME="connect-ai-demo"
BUCKET_SUFFIX="connectai"

PROJECT_ID=$(gcloud config get-value project 2>/dev/null || true)
[[ -n "$PROJECT_ID" && "$PROJECT_ID" != "(unset)" ]] || fatal "Set project: gcloud config set project YOUR_PROJECT_ID"
BUCKET_NAME="${PROJECT_ID}-${BUCKET_SUFFIX}"

note "Project: $PROJECT_ID"
note "Service: $SERVICE_NAME"
note "Bucket:  gs://${BUCKET_NAME}"
printf "${YELLOW}Type the project ID to confirm teardown: ${NC}"
read -r CONFIRM
[[ "$CONFIRM" == "$PROJECT_ID" ]] || fatal "Confirmation mismatch — aborting"

step "Delete Cloud Run service"
if gcloud run services describe "$SERVICE_NAME" --region="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud run services delete "$SERVICE_NAME" --region="$REGION" --project="$PROJECT_ID" --quiet
else
  note "Cloud Run service not present"
fi

step "Delete secrets (read-token, admin-token)"
for s in read-token admin-token; do
  if gcloud secrets describe "$s" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud secrets delete "$s" --project="$PROJECT_ID" --quiet
  else
    note "Secret $s not present"
  fi
done

step "Delete GCS bucket and its contents"
if gcloud storage buckets describe "gs://${BUCKET_NAME}" >/dev/null 2>&1; then
  gcloud storage rm --recursive "gs://${BUCKET_NAME}" --quiet
else
  note "Bucket not present"
fi

step "Local cleanup (.tokens.local, .service-url.local)"
rm -f .tokens.local .service-url.local

step "Done — APIs, billing, and budget alert are left intact."
