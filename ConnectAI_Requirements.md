# ConnectAI Demo Backend — Requirements Document (v3)

**Purpose:** Provide a GCP-hosted backend that generates synthetic RIA data on demand and exposes it through five mock APIs (Salesforce FSC, Salesforce Service Cloud, Charles Schwab, eMoney, Orion) that mimic the real vendor data shapes. CData Connect AI / API Connect registers these endpoints as MCP tools, allowing Claude to demo two use cases against them.

**Owner:** Project sponsor (you)
**Builder:** Claude Code
**Demos supported:** (1) Unified Client Profile, (2) AUM & Revenue

**Change from v2:** All five systems are now fully mocked. Salesforce FSC and Service Cloud use simple REST shapes (Path B) instead of Salesforce's native SOQL/REST. This eliminates the FSC Developer Edition dependency and its 30-day expiration.

---

## 1. Goals & non-goals

### Goals
- Regenerate a fresh, self-consistent dataset across all 5 systems with one HTTP call ("reset mode").
- Serve REST endpoints that vendor-appropriately shape the data — Schwab/eMoney/Orion match real vendor endpoints; Salesforce mocks use simple REST shapes (Path B).
- Stay genuinely on GCP free tier at expected demo volume.
- Include 5 hero households with scripted narratives, plus 20 background households.
- Include 3 years of daily history for balances, transactions, and performance.
- Include intentional cross-system mismatches Claude can flag during the demo.
- **Claude Code automates 100% of GCP setup after the user does the minimum manual steps (account, billing, auth).**
- **No external account dependencies — everything mocked, demo can run any time.**

### Non-goals
- No real authentication, encryption-at-rest beyond GCP defaults, or audit logging.
- No drift mode (date roll-forward) in v1 — every regen is a clean reset.
- No write endpoints on the mock APIs.
- Not a load-tested service. Single-digit QPS is fine.
- **No real Salesforce integration.** Salesforce mocks expose simple REST endpoints; CData uses its generic REST connector against them. Production migration to real Salesforce data via CData's Salesforce-native driver is a known-future-work item.

---

## 2. Architecture

```
                       ┌─────────────────────────────┐
                       │  Cloud Run (FastAPI)        │
                       │  single service, 6 routers  │
                       │  ─ /salesforce/...          │  ← NEW (Path B mock)
                       │  ─ /servicecloud/...        │  ← updated (Path B)
   ┌──────────┐        │  ─ /schwab/...              │
   │  Demo    │──HTTP─▶│  ─ /emoney/...              │
   │ operator │        │  ─ /orion/...               │
   └──────────┘        │  ─ /admin/regenerate        │
                       │     (admin-token-protected) │
                       │                             │
                       │  IN-MEMORY DATA STORE:      │
                       │  loads snapshot.json from   │
                       │  GCS at startup, holds in   │
                       │  module-level dict, reloads │
                       │  on regenerate              │
                       └─────────────┬───────────────┘
                                     │ writes on regenerate
                                     ▼
                          ┌─────────────────────┐
                          │ Cloud Storage       │
                          │ gs://...-connectai/ │
                          │   ├─ latest.json    │
                          │   └─ archive/       │
                          └─────────────────────┘
```

**No FSC Developer Edition. No `load_fsc.py`. No 30-day expiration.**

### Platform choices

| Component | Choice | Why |
|---|---|---|
| Compute | **Cloud Run** (single service) | Free tier: 2M req, 360k GiB-sec, 180k vCPU-sec, 1 GiB egress/month. |
| Data store | **GCS only**, no Firestore | Single ~12 MB JSON snapshot; loaded into memory at startup. |
| Runtime | **Python 3.12 + FastAPI + Pydantic v2** | FastAPI auto-generates OpenAPI at `/openapi.json` for CData ingestion. |
| Container build | **Buildpacks** via `gcloud run deploy --source .` | No Dockerfile. |
| Auth | **Static bearer tokens** | One read token (CData), one admin token (regen). |
| Secrets | **Secret Manager** | Free tier covers our usage. |
| Provisioning | **`scripts/gcp_setup.sh`** | Run once by Claude Code, idempotent. |

**Estimated monthly cost at demo cadence (≤50 demos/month, ≤100 regens): $0.**

### In-memory data store details

```python
# app/datastore.py
class Datastore:
    """Module-level singleton holding the loaded snapshot in memory."""
    households: dict[str, Household]
    clients: dict[str, Client]
    advisors: dict[str, Advisor]
    accounts: dict[str, Account]
    holdings: dict[str, Holding]
    daily_balances: dict[str, dict[date, DailyBalance]]
    transactions: dict[str, Transaction]
    plans: dict[str, Plan]
    cases: dict[str, Case]
    case_comments: dict[str, list[CaseComment]]
    discrepancies: list[Discrepancy]
    reporting_cache: dict[str, ReportingResult]
    analytics_cache: dict[str, AnalyticsResult]   # for Salesforce/ServiceCloud aggregates
    last_regenerated_at: datetime | None

    # indices
    accounts_by_household: dict[str, list[str]]
    holdings_by_account: dict[str, list[str]]
    cases_by_household: dict[str, list[str]]
    households_by_advisor: dict[str, list[str]]
    households_by_tier: dict[str, list[str]]
```

---

## 3. Data model

### Canonical entities

```
Household
  ├── id: str                       ← e.g., "hh-smith"
  ├── name: "The Smith Family"
  ├── tier: "Platinum" | "Gold" | "Silver" | "Bronze"
  ├── primaryAdvisorId: str
  ├── address: { street, city, state, zip }
  ├── phone, email
  ├── isHero: bool
  ├── narrative: str | None
  ├── notes: str | None             ← free-text CRM notes for the demo
  ├── lastContactDate: ISO 8601
  ├── createdDate: ISO 8601
  └── totalAUM: number              ← computed rollup

Client
  ├── id: str                       ← e.g., "c-smith-john"
  ├── householdId: str
  ├── firstName, lastName, dob
  ├── email, phone, ssn (masked: "***-**-1234")
  ├── role: "Primary" | "Spouse" | "Dependent"
  ├── maritalStatus
  ├── employmentStatus: "Employed" | "Retired" | "Self-Employed"
  ├── occupation: str | None
  └── (no external IDs — same ID across all systems)

Advisor
  ├── id: str
  ├── name, email
  └── officeId

Account
  ├── id: str
  ├── householdId: str
  ├── primaryOwnerId: str           ← client ID
  ├── secondaryOwnerIds: [str]
  ├── beneficiaryIds: [str]
  ├── custodian: "Schwab" | "Pershing"
  ├── custodialAccountNumber: str   ← shared across Schwab + Salesforce + Orion
  ├── schwabAccountHash: str
  ├── accountType: "IRA" | "Roth IRA" | "Joint" | "Individual" | "Trust" | "401k"
  ├── feeSchedulePct: number
  ├── openDate: date
  └── status: "Active" | "Closed"

Holding
  ├── id: str
  ├── accountId: str
  ├── symbol, cusip, description
  ├── assetClass: "Equity" | "FixedIncome" | "Cash" | "Alternative"
  ├── quantity: number
  ├── averageCost: number
  └── asOfDate: date

DailyBalance (one per account-day)
  ├── accountId, date
  ├── marketValue, cashBalance, netFlows

Transaction
  ├── id, accountId, tradeDate, settlementDate
  ├── type: TransactionType (Schwab enum)
  ├── symbol, netAmount, quantity, price
  └── description

Plan (eMoney)
  ├── id, clientId
  ├── planName: "Base Facts" | "What-If: Retire at 60" | ...
  ├── probabilityOfSuccess: 0–1
  ├── confidenceAge: number
  ├── goals: [{ id, name, type, targetAmount, targetDate, fundedPct }]
  └── lastModified

Case (Service Cloud)
  ├── id
  ├── caseNumber: "00001234"
  ├── householdId, primaryClientId
  ├── subject, description
  ├── status: "New" | "In Process" | "On Hold" | "Closed"
  ├── priority: "High" | "Medium" | "Low"
  ├── origin: "Phone" | "Email" | "Web"
  ├── type, reason
  ├── createdDate, closedDate, lastModifiedDate
  ├── ownerAdvisorId
  └── isEscalated

CaseComment
  ├── id, caseId
  ├── author, createdDate
  └── body

Goal (independent entity, lives in Salesforce and partially mirrors eMoney plan goals)
  ├── id, householdId, primaryClientId
  ├── name: "Retirement", "College for Emma", ...
  ├── type: "Retirement" | "Education" | "MajorPurchase" | "Legacy"
  ├── targetAmount, targetDate
  ├── currentFunding: number
  └── fundedPct: number             ← currentFunding / targetAmount

Discrepancy
  ├── id, kind
  ├── affectedHouseholdId
  ├── description
  └── systemsInvolved: [str]
```

### Snapshot file structure

`gs://{BUCKET}/latest.json`:
```json
{
  "version": 3,
  "regeneratedAt": "2026-05-11T14:32:01Z",
  "seed": 42,
  "households": { "hh-smith": {...}, ... },
  "clients": { "c-smith-john": {...}, ... },
  "advisors": { "adv-chen": {...}, ... },
  "accounts": { ... },
  "holdings": { ... },
  "dailyBalances": { ... },
  "transactions": { ... },
  "plans": { ... },
  "cases": { ... },
  "caseComments": { ... },
  "goals": { ... },
  "discrepancies": [...],
  "reportingCache": {...},
  "analyticsCache": {...}
}
```

Estimated size: ~10–14 MB uncompressed.

### Five hero households (locked narratives)

1. **The Smith Family** — `hh-smith` — $2.4M AUM, Platinum tier, John (58) retiring in 3 years, Jane (56). Open service case about a delayed wire. eMoney plan shows 87% probability of success. Schwab IRA + joint brokerage + Roth.
2. **The Chen Trust** — `hh-chen` — $5.1M AUM, Platinum, family trust with 3 beneficiaries. Recently rebalanced. eMoney plan includes education funding for two grandchildren. No open cases.
3. **Maria Rodriguez** — `hh-rodriguez` — $890K AUM, Gold, recent widow, complex estate situation. Two open Service Cloud cases (beneficiary update, account retitle). eMoney plan recently updated, 72% probability.
4. **The Johnson Family** — `hh-johnson` — $1.7M AUM, Gold, pre-retiree couple, both still working. Heavy equity allocation. No open cases. Strong YTD performance.
5. **David Park** — `hh-park` — $340K AUM, Silver, young accumulator, age 34. Single Roth IRA + taxable. Aggressive growth allocation. eMoney plan shows 94% probability.

### Cross-system reconciliation rules (enforced at generation)

For any household H:
- `households[H].totalAUM` = sum of latest `dailyBalances[A]` over all H's active accounts.
- Each account `A` exists in **Salesforce** `/salesforce/v1/households/{H}/financial-accounts`, **Schwab** `/accounts`, and **Orion** `/Portfolio/Accounts` with identical `custodialAccountNumber`.
- Orion billing market value for H = H's `totalAUM` × prevailing fee schedule.
- Service Cloud `Case.householdId` resolves to a Salesforce household.
- Salesforce `goals` for a hero client mirror eMoney `expenses?isGoal=true` for the same client (one-to-one), except for the seeded Chen Trust discrepancy.

### Seeded discrepancies (3 total)

| Hero | Discrepancy | Where it shows |
|---|---|---|
| Smith Family | Schwab IRA balance is $1,247.50 higher than Orion's, due to a pending dividend not yet posted to Orion | Schwab `/accounts` returns higher value than Orion `/Portfolio/Accounts` for same `custodialAccountNumber` |
| Chen Trust | One eMoney goal is missing from Salesforce goals | eMoney `/clients/{id}/expenses?isGoal=true` returns 3 goals; Salesforce `/households/{id}/goals` returns 2 |
| Rodriguez | Service Cloud case references an account that exists in Schwab as "Active" but is marked `status: "Closed"` in Orion | Case open but underlying account marked closed in portfolio system |

---

## 4. API endpoint contracts

### 4.1 Salesforce FSC mock — `/salesforce/v1/*` (Path B — simple REST)

| Method | Path | Returns | Notes |
|---|---|---|---|
| GET | `/salesforce/v1/households` | `[{id, name, tier, primaryAdvisorId, primaryAdvisorName, totalAUM, lastContactDate, isHero}]` | Supports `?tier=Platinum`, `?advisorId=`, `?limit=`, `?orderBy=aum_desc\|aum_asc\|name`. Default `limit=100`. |
| GET | `/salesforce/v1/households/{id}` | full Household object including address, phone, email, notes, member count | 404 if not found |
| GET | `/salesforce/v1/households/{id}/members` | `[Client]` for all members | Includes role (Primary/Spouse/Dependent) |
| GET | `/salesforce/v1/households/{id}/goals` | `[Goal]` with currentFunding and fundedPct | |
| GET | `/salesforce/v1/households/{id}/financial-accounts` | `[{id, custodialAccountNumber, custodian, accountType, primaryOwnerName, currentValue, status}]` | CRM-flavored view of accounts; references same custodialAccountNumber as Schwab/Orion |
| GET | `/salesforce/v1/clients/{id}` | one Client with employment, marital status, contact info | |
| GET | `/salesforce/v1/advisors` | `[Advisor]` | |
| GET | `/salesforce/v1/advisors/{id}` | one Advisor | |
| GET | `/salesforce/v1/advisors/{id}/households` | `[Household]` summary | |
| GET | `/salesforce/v1/analytics/aum-by-tier` | `[{tier, householdCount, totalAUM, avgAUM}]` | All 4 tiers, sorted by tier ordinal |
| GET | `/salesforce/v1/analytics/aum-by-advisor` | `[{advisorId, advisorName, householdCount, totalAUM, avgAUM}]` | Sorted by totalAUM desc |
| GET | `/salesforce/v1/analytics/aum-by-advisor-and-tier` | `[{advisorId, advisorName, tier, householdCount, totalAUM}]` | Cross-tab for the AUM & Revenue demo |

### 4.2 Service Cloud mock — `/servicecloud/v1/*` (Path B — simple REST)

| Method | Path | Returns | Notes |
|---|---|---|---|
| GET | `/servicecloud/v1/cases` | `[Case]` | Supports `?householdId=`, `?status=open\|closed\|all` (default `open`), `?priority=High\|Medium\|Low`, `?advisorId=`, `?limit=` |
| GET | `/servicecloud/v1/cases/{id}` | full Case | 404 if not found |
| GET | `/servicecloud/v1/cases/{id}/comments` | `[CaseComment]` ordered by createdDate ascending | |
| GET | `/servicecloud/v1/households/{id}/cases` | `[Case]` for a household | Convenience endpoint; equivalent to `/cases?householdId={id}&status=all` |
| GET | `/servicecloud/v1/analytics/case-summary` | `{ byStatus: {New, InProcess, OnHold, Closed}, byPriority: {High, Medium, Low}, byOrigin: {Phone, Email, Web}, total }` | |
| GET | `/servicecloud/v1/analytics/cases-aging` | `[{bucket: "0-7d"\|"7-30d"\|"30+d", count, avgAgeDays}]` | Open cases only |

### 4.3 Schwab — `/schwab/trader/v1/*` (matches real Schwab Trader API)

Re-implemented in FastAPI using the community OpenAPI spec at github.com/Patch-Code-Prosperity/Schwab-API-Sandbox as the reference. Paths and shapes match real Schwab Trader API.

| Method | Path | Returns |
|---|---|---|
| GET | `/schwab/trader/v1/accounts/accountNumbers` | `[{accountNumber, hashValue}]` |
| GET | `/schwab/trader/v1/accounts` | `[{securitiesAccount: {...}}]` (balances) |
| GET | `/schwab/trader/v1/accounts?fields=positions` | with positions |
| GET | `/schwab/trader/v1/accounts/{accountHash}` | single `{securitiesAccount}` |
| GET | `/schwab/trader/v1/accounts/{accountHash}?fields=positions` | with positions |
| GET | `/schwab/trader/v1/accounts/{accountHash}/transactions` | required: `startDate`, `endDate`, `types` |

Pydantic models match the community OpenAPI exactly.

### 4.4 eMoney — `/emoney/*` (matches real eMoney API)

| Method | Path | Returns |
|---|---|---|
| GET | `/emoney/clients` | `[{clientId, externalId, firstName, lastName, dob, maritalStatus, owningAdvisorId}]` |
| GET | `/emoney/clients/{clientId}` | single client |
| GET | `/emoney/clients/{clientId}/assets` | `[{name, type, value, sourceSystemId}]` |
| GET | `/emoney/clients/{clientId}/liabilities` | `[{name, type, balance, interestRate}]` |
| GET | `/emoney/clients/{clientId}/incomes` | `[{name, type, amount, inflationRate}]` |
| GET | `/emoney/clients/{clientId}/expenses?isGoal=true\|false` | `[{name, start, end, amount, type, isGoal}]` |
| GET | `/emoney/clients/{clientId}/networth` | `{assets, liabilities, net}` |
| GET | `/emoney/clients/{clientId}/plans` | `[{planId, planName, probabilityOfSuccess, confidenceAge, lastModified}]` |
| GET | `/emoney/clients/{clientId}/plans/{planId}` | full plan |

Note: eMoney uses `clientId` paths, but our Client.id (`c-smith-john`) is the same string passed in. No ID mapping needed.

### 4.5 Orion — `/orion/api/v1/*` (matches real Orion API)

| Method | Path | Returns |
|---|---|---|
| GET | `/orion/api/v1/Authorization/User` | `{userId, firmId, isAdvisor}` |
| GET | `/orion/api/v1/Portfolio/Clients` | households; supports `?hasValue=true`, `?$select=`, `?$top=`, `?$skip=` |
| GET | `/orion/api/v1/Portfolio/Clients/{id}` | single household |
| GET | `/orion/api/v1/Portfolio/Registrations` | `?clientId=` filter |
| GET | `/orion/api/v1/Portfolio/Accounts` | `?hasValue=true`, `?clientId=` |
| GET | `/orion/api/v1/Portfolio/Accounts/{id}` | single account |
| GET | `/orion/api/v1/Portfolio/Assets` | `?hasValue=true`, `?accountId=` |
| GET | `/orion/api/v1/Portfolio/Transactions` | `?startDate=`, `?accountId=` |
| GET | `/orion/api/v1/Portfolio/Custodians/Simple` | reference data |
| GET | `/orion/api/v1/Portfolio/Representatives` | advisors |
| POST | `/orion/api/v1/Reporting/Scope` | calculation engine — see body schema in v2 |
| GET | `/orion/api/v1/Billing/Schedules` | fee schedules |
| GET | `/orion/api/v1/Billing/Instances` | list bill instances |
| GET | `/orion/api/v1/Billing/Instances/{id}` | one bill instance |
| GET | `/orion/api/v1/Billing/BillGenerator/Instance/{id}/ClientList` | per-client bill list |

### 4.6 Admin — `/admin/*`

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/admin/regenerate` | admin token | Generate fresh world, write snapshot, reload in-process |
| GET | `/admin/health` | none | `{status, lastRegeneratedAt, snapshotAge}` |
| GET | `/admin/snapshot/latest` | admin token | Return the current snapshot JSON |

---

## 5. Authentication

Two bearer tokens in Secret Manager:
- `READ_TOKEN` — required on all `/salesforce/*`, `/servicecloud/*`, `/schwab/*`, `/emoney/*`, `/orion/*` endpoints
- `ADMIN_TOKEN` — required on `/admin/regenerate` and `/admin/snapshot/latest`

Bad/missing token = 401.

---

## 6. Data generation logic

### Entry point
`POST /admin/regenerate` → `services/generator.py::regenerate_world(seed: int | None)`.
- If `seed` is `None`, use fixed default.
- Anchor everything to `date.today()`, history extends 3 years back.

### Algorithm

1. Build canonical entities in memory.
2. Generate advisors (5 across 2 offices) with stable IDs like `adv-chen`, `adv-rodriguez`.
3. Generate 5 hero households with locked specs from section 3, using stable IDs (`hh-smith`, etc.).
4. Generate 20 background households (deterministic from seed). Tier distribution: 2 Platinum, 6 Gold, 8 Silver, 4 Bronze.
5. Generate 3 years of daily balance history per account via GBM walk (μ per allocation, σ ≈ 12% annualized). Walk backwards from target balance.
6. Generate transactions from net flows + monthly rebalancing + quarterly dividends.
7. Generate eMoney plans (one Base Facts per hero, optional What-If for Smith and Rodriguez). Probability of success deterministic from seed.
8. Generate Salesforce goals for each hero, mirroring eMoney plan goals (except Chen Trust discrepancy: drop one goal from Salesforce).
9. Generate 8 Service Cloud cases per the narrative spec, with 1–3 comments each.
10. Inject the 3 seeded discrepancies AFTER rollups so they don't propagate.
11. Precompute `reportingCache` for Orion (entity × calc × dateRange combos).
12. Precompute `analyticsCache` for Salesforce and Service Cloud aggregate endpoints (AUM by tier, by advisor, cross-tab; case summary, aging buckets).
13. Compute `totalAUM` rollups on households.
14. Serialize to JSON.
15. Upload to `gs://{BUCKET}/latest.json` and `gs://{BUCKET}/archive/snapshot-{ISO}.json`.
16. Atomically swap the in-process datastore.
17. Update `last_regenerated_at`.
18. Return summary JSON.

### Performance budget
Full regen <30s. Snapshot load <2s. Endpoint reads <50ms p99 (all in-memory).

---

## 7. Repository layout

```
connect-ai-demo/
├── README.md
├── DEMO_SCRIPT.md
├── pyproject.toml
├── Procfile
├── .env.example
├── .gcloudignore
├── .gitignore
├── scripts/
│   ├── gcp_setup.sh
│   ├── gcp_teardown.sh
│   ├── deploy.sh
│   └── smoke_test.py
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── auth.py
│   ├── config.py
│   ├── datastore.py
│   ├── snapshot_io.py
│   ├── gcs_client.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── core.py
│   │   ├── salesforce.py
│   │   ├── servicecloud.py
│   │   ├── schwab.py
│   │   ├── emoney.py
│   │   └── orion.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── salesforce.py
│   │   ├── servicecloud.py
│   │   ├── schwab.py
│   │   ├── emoney.py
│   │   ├── orion.py
│   │   └── admin.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── generator.py
│   │   ├── heroes.py
│   │   ├── pricing.py
│   │   ├── reporting_cache.py
│   │   └── analytics_cache.py
│   └── transformers/
│       ├── __init__.py
│       ├── to_salesforce.py
│       ├── to_servicecloud.py
│       ├── to_schwab.py
│       ├── to_emoney.py
│       └── to_orion.py
└── tests/
    ├── test_generator.py
    ├── test_reconciliation.py
    ├── test_snapshot_roundtrip.py
    ├── test_salesforce_endpoints.py
    ├── test_servicecloud_endpoints.py
    ├── test_schwab_shapes.py
    ├── test_orion_endpoints.py
    └── test_emoney_endpoints.py
```

**No `scripts/load_fsc.py`.**

---

## 8. GCP setup automation

### What the user does manually (one-time, ~15 minutes)
1. Sign in to console.cloud.google.com, accept ToS.
2. Create a project (note ID).
3. Billing → create billing account, add card, link to project.
4. Install gcloud CLI locally.
5. Run `gcloud auth login` and `gcloud auth application-default login`.
6. Run `gcloud config set project {PROJECT_ID}`.
7. Hand control to Claude Code.

### What Claude Code does (via `scripts/gcp_setup.sh`)
1. Preflight checks: auth, project, billing.
2. Enable APIs: run, storage, secretmanager, cloudbuild, artifactregistry, cloudbilling.
3. Create budget alert at $5/month with email notifications.
4. Create GCS bucket `${PROJECT_ID}-connectai` in us-central1, uniform access.
5. Set lifecycle rule: archive/ objects deleted after 30 days.
6. Generate READ_TOKEN and ADMIN_TOKEN (openssl rand -hex 24), write to `.tokens.local`.
7. Create Secret Manager secrets.
8. Grant Compute Engine service account: secretAccessor on secrets, objectAdmin on bucket.
9. Deploy to Cloud Run with correct flags.
10. Capture service URL to `.service-url.local`.
11. Run smoke test.
12. Print summary.

Idempotent. Re-running is a no-op.

---

## 9. Testing requirements

### Unit tests
- Generator determinism (same seed → identical state)
- Snapshot roundtrip (serialize → deserialize → identical)
- Cross-system reconciliation passes (except where discrepancies seeded)
- Discrepancies present exactly as specified
- Schwab response shapes validate against community OpenAPI
- Salesforce analytics endpoints return totals matching sum-of-parts (e.g., sum of AUM across tiers = grand total)
- Service Cloud cases-aging buckets sum to total open cases

### Smoke test
Hits every endpoint with realistic params; PASS/FAIL per endpoint.

### Demo rehearsal
`DEMO_SCRIPT.md` lists every prompt the demo will use, expected systems hit, expected narrative beats.

---

## 10. Acceptance criteria

1. After user completes section 8 manual steps, running `bash scripts/gcp_setup.sh` provisions everything end-to-end with zero additional input, in under 10 minutes.
2. `POST /admin/regenerate` returns 200 within 30s.
3. `python scripts/smoke_test.py` passes against deployed URL.
4. `pytest` passes locally.
5. README has "demo day runbook" — single command: `curl -X POST $SERVICE_URL/admin/regenerate ...`
6. `bash scripts/gcp_teardown.sh` cleanly removes everything.
7. **Demo can run any day with no external account dependencies** (no FSC Dev Edition, no Salesforce reset cadence).

---

## 11. Deferred / out of scope

- **Drift mode** — deferred to v2.
- **CData connector profile authoring** — done by you, not Claude Code. Use `/openapi.json` for spec.
- **Real Salesforce integration via CData's Salesforce-native driver** — known future work when migrating to real client data. Will require Claude prompt updates to handle SOQL response shapes.
- **Custom domain / TLS** — not needed.
