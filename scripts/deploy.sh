#!/usr/bin/env bash
# Redeploy ConnectAI demo backend (code-only — does not touch infra).
# Assumes scripts/gcp_setup.sh has already run successfully.

set -euo pipefail

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
step()  { printf "${GREEN}==>${NC} %s\n" "$*"; }
fatal() { printf "${RED}!!!${NC} %s\n" "$*" >&2; exit 1; }

REGION="us-central1"
SERVICE_NAME="connect-ai-demo"

PROJECT_ID=$(gcloud config get-value project 2>/dev/null || true)
[[ -n "$PROJECT_ID" && "$PROJECT_ID" != "(unset)" ]] || fatal "Set project: gcloud config set project YOUR_PROJECT_ID"

BUCKET_NAME="${PROJECT_ID}-connectai"

step "Redeploying $SERVICE_NAME in $REGION"
gcloud run deploy "$SERVICE_NAME" \
  --source=. \
  --region="$REGION" \
  --project="$PROJECT_ID" \
  --allow-unauthenticated \
  --memory=512Mi \
  --cpu=1 \
  --max-instances=3 \
  --set-secrets="READ_TOKEN=read-token:latest,ADMIN_TOKEN=admin-token:latest" \
  --set-env-vars="GCS_BUCKET=${BUCKET_NAME},GCP_PROJECT=${PROJECT_ID}" \
  --quiet

SERVICE_URL=$(gcloud run services describe "$SERVICE_NAME" \
  --region="$REGION" --project="$PROJECT_ID" --format="value(status.url)")
printf '%s\n' "$SERVICE_URL" >".service-url.local"
chmod 600 .service-url.local

step "Deployed: $SERVICE_URL"
