# ConnectAI Demo Backend

A GCP-hosted FastAPI service that generates synthetic RIA data on demand and serves it through five mock vendor APIs (Salesforce FSC, Salesforce Service Cloud, Charles Schwab, eMoney Advisor, Orion). CData Connect AI / API Connect registers these endpoints as MCP tools so Claude can demo two use cases — **Unified Client Profile** and **AUM & Revenue** — without any external account dependencies.

See `ConnectAI_Requirements.md` for the authoritative spec and `ConnectAI_API_Reference.md` for the vendor endpoint reference.

---

## First-time setup

The user does these **once, by hand** (~15 minutes):

1. Sign in to [console.cloud.google.com](https://console.cloud.google.com), accept ToS.
2. Create a GCP project (note the project ID).
3. Billing → create billing account, add a card, link it to the project.
4. Install the `gcloud` CLI locally.
5. Run `gcloud auth login` and `gcloud auth application-default login`.
6. Run `gcloud config set project YOUR_PROJECT_ID`.

Then, from the project root, run:

```bash
bash scripts/gcp_setup.sh
```

That single script:

- Validates auth + billing + tooling (`openssl`, `curl`).
- Enables APIs (`run`, `storage`, `secretmanager`, `cloudbuild`, `artifactregistry`, `cloudbilling`, `billingbudgets`).
- Creates a `$5/month` budget alert with 50/90/100% thresholds.
- Creates a GCS bucket `${PROJECT_ID}-connectai` in `us-central1` with uniform access and a 30-day lifecycle rule on `archive/`.
- Generates `READ_TOKEN` and `ADMIN_TOKEN` (saved to `.tokens.local`, gitignored, `chmod 600`).
- Creates Secret Manager secrets `read-token` and `admin-token`.
- Grants the Compute Engine service account `roles/secretmanager.secretAccessor` on both secrets and `roles/storage.objectAdmin` on the bucket.
- Deploys to Cloud Run (`--memory 512Mi --cpu 1 --max-instances 3`).
- Captures the service URL to `.service-url.local`.
- Triggers the first regenerate, then runs the end-to-end smoke test.

Re-running on a fully provisioned environment is a clean no-op.

**Windows users:** the bash scripts need Git Bash or WSL. Once the deploy completes, all subsequent operations (curl + the Python smoke test) work from PowerShell.

---

## Demo day runbook

Single command to refresh the world before a demo:

```bash
curl -X POST "$SERVICE_URL/admin/regenerate" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

`$SERVICE_URL` is in `.service-url.local`; `$ADMIN_TOKEN` is in `.tokens.local`. Regen + snapshot upload runs in <30 s.

---

## Local development

Run uvicorn against a local snapshot file (no GCP needed):

```bash
# Generate one snapshot to a local file
export READ_TOKEN=$(openssl rand -hex 24)
export ADMIN_TOKEN=$(openssl rand -hex 24)
export LOCAL_SNAPSHOT_PATH=./snapshots/dev.json

# Boot the server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080

# In another shell, populate the snapshot
curl -X POST http://127.0.0.1:8080/admin/regenerate \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" -d '{}'
```

Run the test suite:

```bash
python -m pytest tests/
```

PowerShell equivalent for env vars:

```powershell
$env:READ_TOKEN  = "..."
$env:ADMIN_TOKEN = "..."
$env:LOCAL_SNAPSHOT_PATH = "C:\path\to\snapshots\dev.json"
```

---

## Endpoint catalog

All read endpoints require `Authorization: Bearer $READ_TOKEN`. The admin endpoints require `$ADMIN_TOKEN`. OpenAPI spec is published at `$SERVICE_URL/openapi.json` — point CData at it.

### Salesforce FSC (Path B simple REST)

```bash
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/salesforce/v1/households?tier=Platinum"

curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/salesforce/v1/households/hh-smith/financial-accounts"

curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/salesforce/v1/analytics/aum-by-advisor-and-tier"
```

### Salesforce Service Cloud (Path B simple REST)

```bash
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/servicecloud/v1/cases?status=open&priority=High"

curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/servicecloud/v1/analytics/cases-aging"
```

### Schwab Trader API

```bash
# Map account numbers to opaque hashes
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/schwab/trader/v1/accounts/accountNumbers"

# One account with positions
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/schwab/trader/v1/accounts/{accountHash}?fields=positions"

# Transactions (required: startDate, endDate, types)
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/schwab/trader/v1/accounts/{accountHash}/transactions?startDate=2025-01-01&endDate=2026-05-01&types=TRADE,DIVIDEND_OR_INTEREST"
```

### eMoney

```bash
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/emoney/clients/c-smith-john/plans"

# Goal-flagged expenses (the eMoney source for the AUM & Revenue narrative)
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/emoney/clients/c-chen-robert/expenses?isGoal=true"
```

### Orion

```bash
curl -H "Authorization: Bearer $READ_TOKEN" \
  "$SERVICE_URL/orion/api/v1/Portfolio/Clients?hasValue=true"

# Reporting/Scope — the heart of AUM & Revenue
curl -X POST "$SERVICE_URL/orion/api/v1/Reporting/Scope" \
  -H "Authorization: Bearer $READ_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "entity": "Household",
    "entityIds": [1001],
    "calculations": [
      {"type": "AccountValue", "name": "AUM"},
      {"type": "Performance", "name": "TWR_1Y",
       "performanceOption": {"calculationMethod": "TWR", "annualize": true, "calcGrossOfFees": false},
       "dateRange": {"quickDate": "TrailingOneYear"}}
    ]
  }'
```

---

## CData hookup notes

Use CData's **generic REST connector** for all five systems — point each connector profile at the matching base URL:

| System          | Base URL                                    |
|-----------------|---------------------------------------------|
| Salesforce FSC  | `$SERVICE_URL/salesforce/v1`                |
| Service Cloud   | `$SERVICE_URL/servicecloud/v1`              |
| Schwab          | `$SERVICE_URL/schwab/trader/v1`             |
| eMoney          | `$SERVICE_URL/emoney`                       |
| Orion           | `$SERVICE_URL/orion/api/v1`                 |

OpenAPI for ingestion: `$SERVICE_URL/openapi.json`.

**Explicit:** Salesforce and Service Cloud use **generic REST**, not CData's Salesforce-native driver. Migration to real client data via the Salesforce-native driver (with SOQL response shapes) is documented as future work — see `ConnectAI_Requirements.md` section 11.

---

## Troubleshooting

- **Cold start delays.** First request after >15 min of idle can take 2–3 s (Cloud Run + snapshot rehydration from GCS). Subsequent reads are <50 ms.
- **`503` on read endpoints.** Datastore is empty — the snapshot didn't load. Either GCS is misconfigured or a regenerate hasn't run. Hit `POST /admin/regenerate` to populate it.
- **`401` on `/admin/...`.** Confirm you're sending the **admin** token (in `.tokens.local`'s `ADMIN_TOKEN=...` line), not the read token.
- **IAM errors after deploy.** The compute service account must have `roles/secretmanager.secretAccessor` and `roles/storage.objectAdmin`. `gcp_setup.sh` grants these — re-running the script is idempotent.
- **Smoke test failures.** Re-run `python scripts/smoke_test.py $SERVICE_URL` after a regenerate; the script prints a per-endpoint PASS/FAIL summary.

---

## Layout

```
app/
  main.py               # FastAPI app + lifespan
  config.py             # env-var settings
  auth.py               # bearer-token dependencies
  datastore.py          # in-memory singleton with atomic swap
  snapshot_io.py        # GCS / local-file serialize+hydrate
  gcs_client.py
  models/               # Pydantic models (canonical + per vendor)
  routers/              # FastAPI routers (5 vendors + admin)
  services/             # generator, heroes, pricing, caches
  transformers/         # canonical -> vendor shapes
scripts/
  gcp_setup.sh          # one-shot provisioning
  gcp_teardown.sh
  deploy.sh             # redeploy code only
  smoke_test.py
tests/                  # pytest suite (~110 tests)
```

---

## Tearing down

```bash
bash scripts/gcp_teardown.sh
```

Deletes the Cloud Run service, the bucket (with contents), and the secrets. Leaves the project, billing, and API enablement intact. Confirmation prompt forces you to retype the project ID.
