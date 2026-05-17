# GCP Setup Guide — ConnectAI Demo Backend

## ⚠️ Architecture revision before you start

While verifying free-tier limits, I found that the original design (Firestore + GCS) would not actually stay free. Firestore's free tier caps writes at **20,000/day**, and one full regeneration writes ~55,000 entities. You'd be paying ~$1–5/month, which is small but not zero.

**Revised architecture: drop Firestore entirely. Use GCS as the only datastore.**

```
                 ┌─────────────────────────────┐
                 │  Cloud Run (FastAPI)        │
                 │  loads snapshot.json into   │
                 │  memory at startup          │
                 │  serves all reads from RAM  │
   CData ───────▶│                             │
                 │  POST /admin/regenerate     │
                 │  writes new snapshot.json   │
                 │  to GCS, reloads in-process │
                 └─────────────┬───────────────┘
                               │
                               ▼
                  ┌─────────────────────┐
                  │ Cloud Storage       │
                  │ gs://...-snapshots/ │
                  │   ├─ latest.json    │
                  │   └─ archive/       │
                  └─────────────────────┘
```

**Why this is better:**
- Truly free at our demo volume (one ~10 MB JSON file, one GCS write per regen)
- Faster: in-memory lookups beat any database for our read patterns (everything is keyed by ID)
- Simpler: no Firestore client, no batched writes, no indices, no schema migrations
- Cold start adds ~1–2 seconds to load the snapshot — fine for demos

**What to do about the docs you already have:** the Requirements doc and Claude Code prompt both reference Firestore. Two options:
1. **Update them yourself** — find/replace "Firestore" with "in-memory dict loaded from GCS snapshot" in the requirements doc, and add this revision note to the top of the Claude Code prompt before pasting.
2. **Ask me to regenerate them** — I can produce updated versions in the next turn.

Option 2 is cleaner. The rest of this guide assumes you'll go with option 2 (i.e., the build uses GCS-only). Everything below works either way for GCP setup — Firestore steps are clearly marked "skip if using GCS-only."

---

## What you need before you start

- A Google account (regular gmail.com is fine, doesn't need to be a Google Workspace)
- A credit card (required to enable billing, but you'll set a budget alert at $5 to make sure you never get charged)
- ~30 minutes for first-time setup

---

## Step 1 — Create a billing-enabled GCP project

1. Go to **https://console.cloud.google.com**. Sign in with your Google account.
2. If this is your first time on GCP, accept the terms of service. You may be offered a **$300 free credit for 90 days** — accept it. (It's a safety net; you won't actually use any of it.)
3. Top of the page, click the project dropdown → **NEW PROJECT**.
4. Project name: `connectai-demo` (or whatever you want).
5. Note the **Project ID** that gets auto-generated (something like `connectai-demo-12345`). You'll need this constantly. Write it down.
6. Click **Create**. Wait ~30 seconds.
7. Switch to the new project using the dropdown.

### Link billing
1. Left menu (the ☰ icon) → **Billing**.
2. If you don't have a billing account: create one. Add a credit card.
3. Link the billing account to the `connectai-demo` project.

### CRITICAL: set a budget alert before doing anything else
1. **Billing** → **Budgets & alerts** → **CREATE BUDGET**.
2. Name: `connectai-safety-net`
3. Scope: select your project.
4. Amount: **$5/month** (you should never come close to this; the alert is just a tripwire).
5. Threshold alerts: 50%, 90%, 100%.
6. Enter your email for alerts.
7. Save.

If you ever get an alert email, something has gone wrong. At $5 you have plenty of margin to investigate without real damage.

---

## Step 2 — Install the gcloud CLI

This is the command-line tool you'll use for everything from here on.

### macOS
```bash
brew install --cask google-cloud-sdk
```

### Linux
```bash
curl https://sdk.cloud.google.com | bash
exec -l $SHELL
```

### Windows
Download installer: https://cloud.google.com/sdk/docs/install#windows

### Verify and authenticate
```bash
gcloud --version
gcloud auth login
gcloud auth application-default login
```

The first opens a browser to sign in (used by `gcloud` commands). The second creates application-default credentials (used by the Python SDK when you run scripts locally).

### Point gcloud at your project
```bash
gcloud config set project connectai-demo-12345   # use YOUR project ID
```

Verify:
```bash
gcloud config list
```
Should show `project = connectai-demo-12345`.

---

## Step 3 — Enable the APIs we'll use

```bash
gcloud services enable \
  run.googleapis.com \
  storage.googleapis.com \
  secretmanager.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com
```

This takes 1–2 minutes. The `cloudbuild` and `artifactregistry` APIs are needed because `gcloud run deploy --source .` builds your container on Google Cloud Build and stores it in Artifact Registry.

> **Skip if using GCS-only:** you do NOT need `firestore.googleapis.com`.

---

## Step 4 — Create the GCS bucket

Bucket names are globally unique — your project ID prefix usually works.

```bash
PROJECT_ID=$(gcloud config get-value project)
BUCKET_NAME="${PROJECT_ID}-connectai"

gcloud storage buckets create gs://${BUCKET_NAME} \
  --location=us-central1 \
  --uniform-bucket-level-access
```

`us-central1` is in the free-tier-friendly Tier 1 zone. `--uniform-bucket-level-access` simplifies IAM — Cloud Run will get bucket access via service account, not per-object ACLs.

Verify:
```bash
gcloud storage ls
```

---

## Step 5 — Generate and store the bearer tokens

Two tokens: one for normal API reads (CData uses this), one for admin operations (you use this to regenerate data).

```bash
# generate strong random tokens
READ_TOKEN=$(openssl rand -hex 24)
ADMIN_TOKEN=$(openssl rand -hex 24)

# save to a local file you DO NOT commit
cat > .tokens.local <<EOF
READ_TOKEN=${READ_TOKEN}
ADMIN_TOKEN=${ADMIN_TOKEN}
EOF

echo ".tokens.local" >> .gitignore   # if you have a git repo
```

Print them so you have a record:
```bash
cat .tokens.local
```
**Copy these somewhere safe** (password manager). If you lose them, you regenerate and redeploy.

Now push them to Secret Manager:
```bash
echo -n "${READ_TOKEN}" | gcloud secrets create read-token --data-file=-
echo -n "${ADMIN_TOKEN}" | gcloud secrets create admin-token --data-file=-
```

Verify:
```bash
gcloud secrets list
```

---

## Step 6 — Grant the Cloud Run service account access

When `gcloud run deploy` creates the service for the first time, it uses the Compute Engine default service account. That account needs permission to read the secrets and read/write the bucket.

```bash
PROJECT_ID=$(gcloud config get-value project)
PROJECT_NUMBER=$(gcloud projects describe ${PROJECT_ID} --format='value(projectNumber)')
SA_EMAIL="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

# allow reading secrets
gcloud secrets add-iam-policy-binding read-token \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/secretmanager.secretAccessor"

gcloud secrets add-iam-policy-binding admin-token \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/secretmanager.secretAccessor"

# allow read/write on the bucket
gcloud storage buckets add-iam-policy-binding gs://${PROJECT_ID}-connectai \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/storage.objectAdmin"
```

---

## Step 7 — Deploy

By this point Claude Code has built the FastAPI app. From the repo root:

```bash
PROJECT_ID=$(gcloud config get-value project)
BUCKET_NAME="${PROJECT_ID}-connectai"

gcloud run deploy connectai \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --max-instances 3 \
  --set-secrets="READ_TOKEN=read-token:latest,ADMIN_TOKEN=admin-token:latest" \
  --set-env-vars="GCS_BUCKET=${BUCKET_NAME},GCP_PROJECT=${PROJECT_ID}"
```

First deploy takes 3–5 minutes (Cloud Build is building your container from scratch). Subsequent deploys are faster (1–2 min) because layers are cached.

Notes on flags:
- `--allow-unauthenticated` is correct. We want CData to hit us without GCP IAM. Our own bearer tokens guard the endpoints.
- `--memory 512Mi --cpu 1` is plenty. The whole snapshot is ~10 MB; 512 MiB has headroom.
- `--max-instances 3` caps cost in case something runs away. Demos use 1 instance.
- Secrets are pulled into env vars at container start — no Secret Manager API calls in the hot path.

When it finishes, gcloud prints the service URL:
```
Service URL: https://connectai-xxxxx-uc.a.run.app
```
**Save this URL** — it's what you give to CData.

---

## Step 8 — Smoke test

```bash
SERVICE_URL=https://connectai-xxxxx-uc.a.run.app   # use YOUR URL

# health check — no auth needed
curl ${SERVICE_URL}/admin/health

# trigger first data generation — uses admin token
curl -X POST ${SERVICE_URL}/admin/regenerate \
  -H "Authorization: Bearer ${ADMIN_TOKEN}"

# hit one of the vendor endpoints — uses read token
curl ${SERVICE_URL}/schwab/trader/v1/accounts/accountNumbers \
  -H "Authorization: Bearer ${READ_TOKEN}"
```

You should see:
1. Health: `{"status":"ok","lastRegeneratedAt":null}` (then a timestamp after regen)
2. Regenerate: a summary JSON with counts
3. Schwab: a JSON array of `{accountNumber, hashValue}` pairs

If all three work, you're done with infrastructure setup.

---

## Step 9 — Demo-day runbook

For your demo, here's the sequence. Takes 60 seconds.

```bash
# 1. regenerate fresh data (anchor everything to today)
curl -X POST ${SERVICE_URL}/admin/regenerate \
  -H "Authorization: Bearer ${ADMIN_TOKEN}"

# 2. verify
curl ${SERVICE_URL}/admin/health

# 3. (one-time per demo cycle) reload data into Salesforce FSC Dev Edition
python scripts/load_fsc.py
```

Save these as a shell alias or a 3-line bash script. Run before each demo.

---

## Step 10 — Connect to CData

In CData Connect AI / API Connect:
1. Add a new REST data source.
2. Base URL: your `${SERVICE_URL}` plus the system prefix (e.g., `${SERVICE_URL}/schwab/trader/v1` for Schwab).
3. Authentication: Bearer token, value = your `READ_TOKEN`.
4. Schema discovery: point at `${SERVICE_URL}/openapi.json` — FastAPI auto-generates this and CData can ingest it directly.
5. Repeat for Orion, eMoney, Service Cloud (each with its own base URL prefix).

The Salesforce FSC connection in CData is separate — it uses CData's native Salesforce driver pointed at your Dev Edition org.

---

## Cost monitoring

Once a week, check:
1. **Billing** → **Overview**. Should say $0.00.
2. **Cloud Run** → metrics → **Request count** and **CPU seconds**. Should be tiny.
3. **Cloud Storage** → bucket. Should be <50 MB.

If anything looks wrong, the budget alert (Step 1) catches it well before damage is done.

---

## Tear-down (when you no longer need it)

To shut everything down so it stops existing:

```bash
gcloud run services delete connectai --region us-central1 --quiet
gcloud storage rm -r gs://${PROJECT_ID}-connectai
gcloud secrets delete read-token --quiet
gcloud secrets delete admin-token --quiet
```

Or just delete the entire project: **Billing** → **Manage billing accounts** → close the project. That stops all billing for everything in it.

---

## Common issues

- **Permission denied during deploy:** wait 60s after `gcloud services enable` — the APIs need time to propagate.
- **`PERMISSION_DENIED: failed precondition` reading secrets:** Step 6 didn't run cleanly; re-run the `add-iam-policy-binding` commands.
- **Cold start takes 10+ seconds:** the GCS snapshot is loading. Increase `--memory` to 1Gi if you want faster cold starts, or add `--min-instances 1` (but that costs ~$5/month to keep one instance warm).
- **CData can't hit the endpoint:** check the `Authorization: Bearer` header is being sent. The token is case-sensitive.
- **Regenerate returns 401:** you sent the read token instead of the admin token.

---

## Estimated monthly cost at your usage

Assuming 30 demos/month, each demo regenerates once and hits maybe 500 endpoints:

| Service | Usage | Cost |
|---|---|---|
| Cloud Run requests | ~15,000/month | Free (2M/mo limit) |
| Cloud Run CPU | ~30 minutes active | Free (50 hours/mo limit) |
| Cloud Run egress | ~50 MB | Free (1 GiB/mo limit) |
| Cloud Storage | ~50 MB | Free (5 GB/mo limit) |
| Secret Manager | 2 secrets, ~60 accesses | Free (10k accesses/mo) |
| Cloud Build | 1–2 builds/month | Free (120 build-minutes/day) |
| **Total** | | **$0.00** |

If you suddenly demo 1000 times in a month, the budget alert will warn you, and the worst-case cost is still under $5.

---

## Next: should I regenerate the Requirements doc and Claude Code prompt with the GCS-only architecture?

If yes, ask in your next message and I'll produce updated versions you can paste straight into Claude Code. The build will be measurably simpler — probably saves 1–2 hours of Claude Code time and avoids a real source of bugs (Firestore batched writes are fiddly).
