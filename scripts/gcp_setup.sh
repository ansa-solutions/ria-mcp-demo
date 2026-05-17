#!/usr/bin/env bash
# ConnectAI demo backend — one-shot GCP provisioning script.
#
# Prerequisites (user does these once, by hand):
#   1. Create a GCP project, link billing, and `gcloud auth login`.
#   2. `gcloud auth application-default login`.
#   3. `gcloud config set project {PROJECT_ID}`.
#
# Then run this script from the project root:
#   bash scripts/gcp_setup.sh
#
# Idempotent: re-running on a fully provisioned environment is a clean no-op.

set -euo pipefail

# --- Output helpers ---------------------------------------------------------
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
step()  { printf "${GREEN}==>${NC} %s\n" "$*"; }
note()  { printf "${YELLOW}--->${NC} %s\n" "$*"; }
fatal() { printf "${RED}!!!${NC} %s\n" "$*" >&2; exit 1; }

# --- Constants --------------------------------------------------------------
REGION="us-central1"
SERVICE_NAME="connect-ai-demo"
BUCKET_SUFFIX="connectai"
LIFECYCLE_DAYS=30
BUDGET_AMOUNT="5"  # USD

# --- Preflight --------------------------------------------------------------
step "Preflight checks"

command -v gcloud >/dev/null  || fatal "gcloud not on PATH"
command -v openssl >/dev/null || fatal "openssl not on PATH"
command -v curl >/dev/null    || fatal "curl not on PATH"

ACTIVE_ACCOUNT=$(gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>/dev/null | head -n1)
[[ -n "$ACTIVE_ACCOUNT" ]] || fatal "No active gcloud account. Run: gcloud auth login"
note "Active account: $ACTIVE_ACCOUNT"

PROJECT_ID=$(gcloud config get-value project 2>/dev/null || true)
[[ -n "$PROJECT_ID" && "$PROJECT_ID" != "(unset)" ]] || fatal "Set project: gcloud config set project YOUR_PROJECT_ID"
note "Project: $PROJECT_ID"

PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format="value(projectNumber)")
[[ -n "$PROJECT_NUMBER" ]] || fatal "Unable to resolve project number for $PROJECT_ID"
note "Project number: $PROJECT_NUMBER"

BILLING_STATE=$(gcloud beta billing projects describe "$PROJECT_ID" --format="value(billingEnabled)" 2>/dev/null || echo "false")
[[ "$BILLING_STATE" == "True" || "$BILLING_STATE" == "true" ]] || fatal \
  "Billing is not enabled on $PROJECT_ID. Link a billing account in the GCP console first."
note "Billing: enabled"

BUCKET_NAME="${PROJECT_ID}-${BUCKET_SUFFIX}"
SA_EMAIL="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
TOKENS_FILE=".tokens.local"
SERVICE_URL_FILE=".service-url.local"

# --- Step 2: enable APIs ----------------------------------------------------
step "Enable required APIs"
APIS=(
  run.googleapis.com
  storage.googleapis.com
  secretmanager.googleapis.com
  cloudbuild.googleapis.com
  artifactregistry.googleapis.com
  cloudbilling.googleapis.com
  billingbudgets.googleapis.com
)
gcloud services enable "${APIS[@]}" --project="$PROJECT_ID"
note "Sleeping 30s to let API propagation settle"
sleep 30

# --- Step 3: budget alert ---------------------------------------------------
step "Create \$${BUDGET_AMOUNT}/month budget alert"
BILLING_ACCOUNT=$(gcloud beta billing accounts list --filter=open=true \
                    --format="value(name)" --limit=1 2>/dev/null | head -n1)
if [[ -z "$BILLING_ACCOUNT" ]]; then
  note "No open billing accounts visible; skipping budget creation"
else
  BUDGET_NAME="connectai-demo-monthly"
  if gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" \
        --format="value(displayName)" 2>/dev/null | grep -qx "$BUDGET_NAME"; then
    note "Budget '$BUDGET_NAME' already exists"
  else
    gcloud billing budgets create \
      --billing-account="$BILLING_ACCOUNT" \
      --display-name="$BUDGET_NAME" \
      --budget-amount="${BUDGET_AMOUNT}USD" \
      --threshold-rule=percent=0.5 \
      --threshold-rule=percent=0.9 \
      --threshold-rule=percent=1.0 \
      --filter-projects="projects/${PROJECT_NUMBER}" \
      --calendar-period=month 2>/dev/null || note "Budget creation reported an error (may already exist)"
  fi
fi

# --- Step 4: GCS bucket ----------------------------------------------------
step "Create GCS bucket gs://${BUCKET_NAME}"
if gcloud storage buckets describe "gs://${BUCKET_NAME}" >/dev/null 2>&1; then
  note "Bucket already exists"
else
  gcloud storage buckets create "gs://${BUCKET_NAME}" \
    --project="$PROJECT_ID" \
    --location="$REGION" \
    --uniform-bucket-level-access
fi

# --- Step 5: lifecycle rule ------------------------------------------------
step "Apply lifecycle: delete archive/ objects after ${LIFECYCLE_DAYS} days"
LIFECYCLE_TMP=$(mktemp)
cat >"$LIFECYCLE_TMP" <<EOF
{
  "lifecycle": {
    "rule": [
      {
        "action": { "type": "Delete" },
        "condition": { "age": ${LIFECYCLE_DAYS}, "matchesPrefix": ["archive/"] }
      }
    ]
  }
}
EOF
gcloud storage buckets update "gs://${BUCKET_NAME}" --lifecycle-file="$LIFECYCLE_TMP" >/dev/null
rm -f "$LIFECYCLE_TMP"
note "Lifecycle applied"

# --- Step 6: tokens --------------------------------------------------------
step "Generate / load bearer tokens (.tokens.local)"
if [[ -f "$TOKENS_FILE" ]]; then
  note "$TOKENS_FILE exists; reusing"
  # shellcheck disable=SC1090
  source "$TOKENS_FILE"
else
  READ_TOKEN=$(openssl rand -hex 24)
  ADMIN_TOKEN=$(openssl rand -hex 24)
  cat >"$TOKENS_FILE" <<EOF
READ_TOKEN=${READ_TOKEN}
ADMIN_TOKEN=${ADMIN_TOKEN}
EOF
  chmod 600 "$TOKENS_FILE"
  note "Wrote $TOKENS_FILE (chmod 600)"
fi

# --- Step 7: secret manager ------------------------------------------------
step "Create Secret Manager secrets (read-token, admin-token)"
create_secret_if_missing() {
  local name="$1" value="$2"
  if gcloud secrets describe "$name" --project="$PROJECT_ID" >/dev/null 2>&1; then
    note "Secret '$name' already exists; not overwriting"
  else
    printf '%s' "$value" | gcloud secrets create "$name" \
      --replication-policy=automatic --data-file=- --project="$PROJECT_ID"
    note "Created secret '$name'"
  fi
}
create_secret_if_missing "read-token" "$READ_TOKEN"
create_secret_if_missing "admin-token" "$ADMIN_TOKEN"

# --- Step 8: IAM -----------------------------------------------------------
step "Grant IAM to compute service account ($SA_EMAIL)"
for SECRET in read-token admin-token; do
  gcloud secrets add-iam-policy-binding "$SECRET" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/secretmanager.secretAccessor" \
    --project="$PROJECT_ID" >/dev/null
done
gcloud storage buckets add-iam-policy-binding "gs://${BUCKET_NAME}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/storage.objectAdmin" >/dev/null
note "IAM bindings applied"

# --- Step 9: Cloud Run deploy ---------------------------------------------
step "Deploy to Cloud Run ($SERVICE_NAME, $REGION)"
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

# --- Step 10: save service URL --------------------------------------------
step "Capture service URL"
SERVICE_URL=$(gcloud run services describe "$SERVICE_NAME" \
  --region="$REGION" --project="$PROJECT_ID" \
  --format="value(status.url)")
[[ -n "$SERVICE_URL" ]] || fatal "Cloud Run service URL was empty"
printf '%s\n' "$SERVICE_URL" >"$SERVICE_URL_FILE"
chmod 600 "$SERVICE_URL_FILE"
note "Wrote $SERVICE_URL_FILE → $SERVICE_URL"

# --- Step 11: first regenerate --------------------------------------------
step "POST /admin/regenerate to populate the first snapshot"
curl -fsS -X POST "${SERVICE_URL}/admin/regenerate" \
  -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{}' >/dev/null || fatal "First regenerate failed"
note "Regenerate succeeded"

# --- Step 12: smoke test --------------------------------------------------
step "Run smoke test against $SERVICE_URL"
if [[ -f "scripts/smoke_test.py" ]]; then
  python scripts/smoke_test.py "$SERVICE_URL" || fatal "Smoke test failed"
else
  note "scripts/smoke_test.py not found; skipping (will be added in Phase 7)"
fi

# --- Step 13: summary -----------------------------------------------------
step "Done"
cat <<EOF

Service URL:   $SERVICE_URL
Tokens file:   $TOKENS_FILE
Bucket:        gs://${BUCKET_NAME}
Region:        $REGION

Demo day runbook (single command):
  curl -X POST "$SERVICE_URL/admin/regenerate" \\
    -H "Authorization: Bearer \$ADMIN_TOKEN" \\
    -H "Content-Type: application/json" \\
    -d '{}'

OpenAPI for CData ingestion:
  $SERVICE_URL/openapi.json

EOF
