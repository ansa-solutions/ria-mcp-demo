# ConnectAI Mock Backend — CData Connector Spec

A handover document for the CData team to build MCP connectors against the
ConnectAI demo backend. Five mock vendor APIs are exposed under a single
Cloud Run service. Each mock accepts the **same auth shape as the real
vendor API** (with one deliberate simplification on the Salesforce family),
so connector profiles built against this mock will work unchanged in
production after a base-URL swap.

---

## 1. Deployment coordinates

| Item                 | Value                                                                              |
|----------------------|------------------------------------------------------------------------------------|
| Service URL          | `https://connect-ai-demo-3uvdpofnea-uc.a.run.app`                                  |
| OpenAPI spec         | `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/openapi.json`                     |
| Interactive docs     | `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/docs` (Swagger UI)                |
| Region               | `us-central1` (Cloud Run)                                                          |
| Owner contact        | _(fill in before handover)_                                                        |

> **Read token (`access_token` for all five connectors):**
> `950e03175f051fad2e7ce45adb47083918057af5ffb06091`
>
> Every vendor token endpoint (`/schwab/v1/oauth/token`,
> `/emoney/connect/token`, `/orion/api/v1/Security/Token`) returns this same
> opaque string as the issued access token. CData can either (a) hard-code it
> in connector profiles, or (b) configure the OAuth flow against the token
> endpoints — the response payload returns it as `access_token` exactly as a
> real OAuth server would.

The token will rotate when the mock is re-provisioned (`gcp_setup.sh` writes a
fresh one to `.tokens.local`). The current value above is correct for the
**currently-deployed** service.

---

## 2. Connector summary

Five connectors are needed. All use HTTP/JSON and FastAPI publishes a unified
OpenAPI spec at the URL above. Each connector's base URL is a path on the
single mock host; the auth shape varies per vendor.

| Connector            | Base URL (mock)                                                | Auth scheme                                | Token endpoint                                                | Notes                                              |
|----------------------|----------------------------------------------------------------|--------------------------------------------|----------------------------------------------------------------|----------------------------------------------------|
| Salesforce FSC       | `…/salesforce/v1`                                              | Static `Authorization: Bearer <READ_TOKEN>`| _none_ — token is the long-lived READ_TOKEN                    | Generic REST. Salesforce-native driver = future work. |
| Service Cloud        | `…/servicecloud/v1`                                            | Static `Authorization: Bearer <READ_TOKEN>`| _none_                                                          | Generic REST. Same auth as Salesforce FSC mock.    |
| Schwab Trader API    | `…/schwab/trader/v1`                                           | `Authorization: Bearer <access_token>`      | `POST …/schwab/v1/oauth/token`                                  | OAuth 2.0 (mock accepts any client credentials).   |
| eMoney Advisor       | `…/emoney`                                                     | `Authorization: Bearer <access_token>` **and** `API-Key: <key>` | `POST …/emoney/connect/token`                                   | Both headers required on every API call.           |
| Orion                | `…/orion/api/v1`                                               | `Authorization: Session <access_token>`     | `POST …/orion/api/v1/Security/Token`                            | **`Session` scheme, NOT `Bearer`**.                |

The admin / regenerate endpoints (`/admin/health`, `/admin/regenerate`,
`/admin/snapshot/latest`) are NOT part of any vendor connector — they exist
to refresh the world before a demo. The CData team can ignore them.

---

## 3. Per-vendor connector specs

### 3.1 Salesforce FSC

- **Real vendor production path (future migration):** CData's Salesforce-native
  driver speaks SOQL against `https://{instance}.my.salesforce.com/services/data/v60.0/`.
  That migration is **out of scope** for the demo; the mock uses a simplified
  REST shape (called "Path B" internally).
- **Mock base URL:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/salesforce/v1`
- **Auth header:** `Authorization: Bearer 950e03175f051fad2e7ce45adb47083918057af5ffb06091`
- **Connector type:** CData generic REST.

**Endpoints**

| Method | Path                                                | Notes                                                                        |
|--------|------------------------------------------------------|------------------------------------------------------------------------------|
| GET    | `/households`                                        | `?tier=Platinum|Gold|Silver|Bronze`, `?advisorId=`, `?limit=`, `?orderBy=aum_desc|aum_asc|name` |
| GET    | `/households/{id}`                                   |                                                                              |
| GET    | `/households/{id}/members`                           | Returns clients in the household                                             |
| GET    | `/households/{id}/goals`                             | Salesforce-shaped Goal view                                                  |
| GET    | `/households/{id}/financial-accounts`                | CRM-flavoured account list                                                   |
| GET    | `/clients/{id}`                                      |                                                                              |
| GET    | `/advisors`                                          |                                                                              |
| GET    | `/advisors/{id}`                                     |                                                                              |
| GET    | `/advisors/{id}/households`                          |                                                                              |
| GET    | `/analytics/aum-by-tier`                             | `[{tier, householdCount, totalAUM, avgAUM}]`                                 |
| GET    | `/analytics/aum-by-advisor`                          | `[{advisorId, advisorName, householdCount, totalAUM, avgAUM}]`               |
| GET    | `/analytics/aum-by-advisor-and-tier`                 | Cross-tab `[{advisorId, advisorName, tier, householdCount, totalAUM}]`       |

**Try it:**
```bash
curl -H "Authorization: Bearer 950e03175f051fad2e7ce45adb47083918057af5ffb06091" \
  "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/salesforce/v1/households?tier=Platinum"
```

---

### 3.2 Salesforce Service Cloud

- Same auth pattern as Salesforce FSC (static bearer).
- **Mock base URL:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/servicecloud/v1`
- **Auth header:** `Authorization: Bearer 950e03175f051fad2e7ce45adb47083918057af5ffb06091`

**Endpoints**

| Method | Path                                  | Notes                                                                  |
|--------|---------------------------------------|------------------------------------------------------------------------|
| GET    | `/cases`                              | `?householdId=`, `?status=open|closed|all` (default `open`), `?priority=High|Medium|Low`, `?advisorId=`, `?limit=` |
| GET    | `/cases/{id}`                         |                                                                        |
| GET    | `/cases/{id}/comments`                | Sorted ascending by `createdDate`                                      |
| GET    | `/households/{id}/cases`              | Convenience — equivalent to `/cases?householdId={id}&status=all`       |
| GET    | `/analytics/case-summary`             | `{byStatus, byPriority, byOrigin, total}`                              |
| GET    | `/analytics/cases-aging`              | `[{bucket: "0-7d"|"7-30d"|"30+d", count, avgAgeDays}]` — open only     |

---

### 3.3 Schwab Trader API

- **Real production URL:** `https://api.schwabapi.com/trader/v1`
  - Token URL: `https://api.schwabapi.com/v1/oauth/token`
  - OAuth 2.0 with `authorization_code` or `refresh_token` grants.
  - Token TTL 30 min, refresh token TTL 7 days.
- **Mock base URL:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/schwab/trader/v1`
- **Mock token URL:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/schwab/v1/oauth/token`

**Auth flow:**

1. Connector POSTs to the token URL with any `grant_type` + `client_id` + `client_secret`.
   The mock returns:
   ```json
   {
     "access_token": "950e03175f051fad2e7ce45adb47083918057af5ffb06091",
     "refresh_token": "mock-schwab-refresh-token",
     "token_type": "Bearer",
     "expires_in": 1800,
     "scope": "api"
   }
   ```
2. Subsequent API calls send `Authorization: Bearer <access_token>`.

**Endpoints**

| Method | Path                                                       | Notes                                                                    |
|--------|------------------------------------------------------------|--------------------------------------------------------------------------|
| GET    | `/accounts/accountNumbers`                                 | `[{accountNumber, hashValue}]` — map plain numbers to opaque hashes      |
| GET    | `/accounts`                                                | All linked accounts. `?fields=positions` for holdings.                   |
| GET    | `/accounts/{accountHash}`                                  | Single account. `?fields=positions` for holdings.                        |
| GET    | `/accounts/{accountHash}/transactions`                     | **Required**: `startDate`, `endDate`, `types` (comma-separated)          |

**Try it (full OAuth dance):**
```bash
TOK=$(curl -sS -X POST "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/schwab/v1/oauth/token" \
  -d 'grant_type=authorization_code' -d 'code=test' \
  -d 'client_id=demo' -d 'client_secret=demo' \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
curl -H "Authorization: Bearer $TOK" \
  "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/schwab/trader/v1/accounts/accountNumbers"
```

---

### 3.4 eMoney Advisor

- **Real production paths:**
  - Token URL: `https://signin.emaplan.com/connect/token` (prod) / `https://signin-externalbeta2.emaplan.com/connect/token` (sandbox)
  - API base: `https://api.emoneyadvisor.com/` (prod) / `https://api-externalbeta2.emaplan.com/` (sandbox)
  - Real flow uses OAuth 2.0 `client_credentials` with a JWT `client_assertion`
    signed by an X.509 cert. Both an issued **API key** AND the bearer access
    token must be sent on every API call.
- **Mock token URL:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/emoney/connect/token`
- **Mock API base:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/emoney`

**Auth flow:**

1. Connector POSTs to the token URL (form-encoded). All fields are accepted:
   ```
   grant_type=client_credentials
   client_id=<any>
   client_assertion=<any JWT-shaped string>
   client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer
   scope=API
   ```
2. The mock responds:
   ```json
   {
     "access_token": "950e03175f051fad2e7ce45adb47083918057af5ffb06091",
     "token_type": "Bearer",
     "expires_in": 3600,
     "scope": "API"
   }
   ```
3. Every API call must send **both**:
   - `Authorization: Bearer <access_token>`
   - `API-Key: <any non-empty string>`

   The mock validates the bearer matches the issued token. The `API-Key`
   header value isn't validated (any non-empty string passes) — that
   mirrors the way real eMoney issues a per-integration key that the
   consumer just supplies. CData should pick a stable string (e.g.
   `cdata-connectai`) and store it in the connector profile.

**Endpoints**

| Method | Path                                                | Notes                                            |
|--------|------------------------------------------------------|--------------------------------------------------|
| GET    | `/clients`                                           | Primary household members across all 25 hh       |
| GET    | `/clients/{clientId}`                                |                                                  |
| GET    | `/clients/{clientId}/assets`                         | One entry per account the client owns            |
| GET    | `/clients/{clientId}/liabilities`                    | Returns `[]` in v1                               |
| GET    | `/clients/{clientId}/incomes`                        | Synthesized from employment status               |
| GET    | `/clients/{clientId}/expenses`                       | `?isGoal=true` returns plan goals                |
| GET    | `/clients/{clientId}/networth`                       | `{assets, liabilities, net}`                     |
| GET    | `/clients/{clientId}/plans`                          |                                                  |
| GET    | `/clients/{clientId}/plans/{planId}`                 | Full plan including embedded goals               |

**Try it:**
```bash
TOK=$(curl -sS -X POST "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/emoney/connect/token" \
  -d 'grant_type=client_credentials' -d 'client_id=demo' \
  -d 'client_assertion=demo.jwt' -d 'scope=API' \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
curl -H "Authorization: Bearer $TOK" -H "API-Key: cdata-connectai" \
  "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/emoney/clients"
```

---

### 3.5 Orion Advisor Solutions

- **Real production paths:**
  - Token URL: `https://api.orionadvisor.com/api/v1/Security/Token` (Basic auth header)
  - API base: `https://api.orionadvisor.com/api/v1/`
  - Real flow: Basic auth on the token request; access token TTL up to 10 hours.
  - **API calls send `Authorization: Session <access_token>` — note `Session`, NOT `Bearer`.** This is the single biggest gotcha when porting connectors built for other vendors.
- **Mock token URL:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/orion/api/v1/Security/Token`
- **Mock API base:** `https://connect-ai-demo-3uvdpofnea-uc.a.run.app/orion/api/v1`

**Auth flow:**

1. POST to token URL with Basic auth (mock accepts any credentials). Send
   an empty body — Google Cloud Run's frontend requires a `Content-Length`
   header on every POST, so include `-d ''` even though the endpoint reads
   no fields from the body:
   ```bash
   curl -X POST -d '' \
     -H "Authorization: Basic $(printf 'demo:demo' | base64)" \
     "{base}/orion/api/v1/Security/Token"
   ```
   _(Real Orion does not require this; CData's OAuth client always sets
   `Content-Length` correctly.)_
2. Response:
   ```json
   {
     "access_token": "950e03175f051fad2e7ce45adb47083918057af5ffb06091",
     "token_type": "Session",
     "expires_in": 36000
   }
   ```
3. Subsequent API calls: `Authorization: Session <access_token>`.

**Endpoints**

| Method | Path                                                       | Notes                                            |
|--------|------------------------------------------------------------|--------------------------------------------------|
| GET    | `/Authorization/User`                                      | `{userId, firmId, isAdvisor, userName}`          |
| GET    | `/Portfolio/Clients`                                       | `?hasValue=true`, `?$select=`, `?$top=`, `?$skip=` |
| GET    | `/Portfolio/Clients/{id}`                                  | `id` is the integer Orion ID                     |
| GET    | `/Portfolio/Registrations`                                 | `?clientId=`                                     |
| GET    | `/Portfolio/Accounts`                                      | `?hasValue=true`, `?clientId=`                   |
| GET    | `/Portfolio/Accounts/{id}`                                 |                                                  |
| GET    | `/Portfolio/Assets`                                        | `?hasValue=true`, `?accountId=`                  |
| GET    | `/Portfolio/Transactions`                                  | `?startDate=`, `?accountId=`                     |
| GET    | `/Portfolio/Custodians/Simple`                             |                                                  |
| GET    | `/Portfolio/Representatives`                               |                                                  |
| POST   | `/Reporting/Scope`                                         | Multi-calc reporting engine — see §4 below       |
| GET    | `/Billing/Schedules`                                       |                                                  |
| GET    | `/Billing/Instances`                                       |                                                  |
| GET    | `/Billing/Instances/{id}`                                  |                                                  |
| GET    | `/Billing/BillGenerator/Instance/{id}/ClientList`          |                                                  |

**Try it:**
```bash
TOK=$(curl -sS -X POST -d '' \
  -H "Authorization: Basic $(printf 'demo:demo' | base64)" \
  "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/orion/api/v1/Security/Token" \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
curl -H "Authorization: Session $TOK" \
  "https://connect-ai-demo-3uvdpofnea-uc.a.run.app/orion/api/v1/Portfolio/Clients?hasValue=true"
```

---

## 4. Reporting/Scope request body

The Orion `POST /Reporting/Scope` endpoint is the most powerful — used for
AUM, performance, and net-flow calculations across one or many entities.

Request body shape:
```json
{
  "entity": "Household",
  "entityIds": [1001, 1002],
  "asOfDate": "2026-05-12",
  "calculations": [
    { "type": "AccountValue", "name": "AUM" },
    {
      "type": "Performance",
      "name": "TWR_1Y",
      "performanceOption": {
        "calculationMethod": "TWR",
        "annualize": true,
        "calcGrossOfFees": false
      },
      "dateRange": { "quickDate": "TrailingOneYear" }
    },
    {
      "type": "ContributionWithdrawal",
      "name": "NetFlows_QTD",
      "dateRange": { "quickDate": "QuarterToDate" }
    }
  ]
}
```

Response shape (one entry per entityId):
```json
[
  {
    "entity": "Household",
    "entityId": 1001,
    "name": "The Smith Family",
    "asOfDate": "2026-05-12",
    "results": {
      "AUM": 2398752.5,
      "TWR_1Y": 0.0834,
      "NetFlows_QTD": 0.0
    }
  }
]
```

**Mock limitations:**

- Only `entity = "Household"` is implemented. Requests for other entity types
  return `400`.
- Precomputed combinations (AccountValue today, TWR 1Y to today, NetFlows QTD)
  are served from cache; uncommon combinations fall back to a live compute path.
- `entityIds` is the integer Orion-side ID (e.g. 1001 for The Smith Family).
  Retrieve these from `GET /Portfolio/Clients` before invoking Scope.

---

## 5. Seeded discrepancies — the demo's "wow" moments

The synthetic data is deliberately self-consistent across systems EXCEPT for
three locked discrepancies. CData connectors don't need any special handling
for these — they surface naturally when Claude reconciles data across
multiple connectors. Listed here so the CData team understands the data
behavior:

| ID                          | Households / accounts                                          | What you'll see                                                                                       |
|-----------------------------|----------------------------------------------------------------|-------------------------------------------------------------------------------------------------------|
| `disc-smith-balance`        | Smith Family (`hh-smith`), account `850-123456` (Smith IRA)    | Schwab `currentBalances.liquidationValue` = `$950,000.00`; Orion `Portfolio/Accounts.value` = `$948,752.50` (delta $1,247.50, pending dividend not yet posted to Orion). |
| `disc-chen-goal`            | Chen Trust (`hh-chen`)                                         | eMoney `/clients/c-chen-robert/expenses?isGoal=true` returns **3** goals; Salesforce `/households/hh-chen/goals` returns **2** (the Legacy Gift goal is missing). |
| `disc-rodriguez-account`    | Maria Rodriguez (`hh-rodriguez`), account `850-555222`         | Schwab reports the joint-inherited account as **Active**; Orion reports it as **Closed**. The Service Cloud retitle case references this account.                 |

The full canonical truth is in `/admin/snapshot/latest` (admin-token-protected;
not exposed to CData connectors).

---

## 6. Production migration playbook

When swapping each connector from the mock to the real vendor:

| Connector       | Change                                                                                                      |
|-----------------|-------------------------------------------------------------------------------------------------------------|
| Salesforce FSC  | **Driver swap**, not URL swap. Replace generic REST with CData's Salesforce-native driver. SOQL response shapes differ from the mock's Path-B shape; downstream prompts need to be updated. |
| Service Cloud   | Same — Salesforce-native driver.                                                                            |
| Schwab          | Replace base URL (`…/schwab/trader/v1` → `https://api.schwabapi.com/trader/v1`) and token URL (`…/schwab/v1/oauth/token` → `https://api.schwabapi.com/v1/oauth/token`). Supply real client_id / client_secret. |
| eMoney          | Replace base URL (`…/emoney` → `https://api.emoneyadvisor.com/`) and token URL (`…/emoney/connect/token` → `https://signin.emaplan.com/connect/token`). Replace mock JWT with a real cert-signed assertion. Replace `API-Key` value with the issued key. |
| Orion           | Replace base URL prefix only (`…/orion/api/v1` → `https://api.orionadvisor.com/api/v1`). Token URL and the `Session` auth scheme are unchanged. Supply real username/password. |

---

## 7. Operational notes

- **Cold start.** First request after >15 min idle may take 2–3 s. Subsequent
  reads are <50 ms. Tell Claude to retry if a request times out.
- **Token endpoints always return the same access token.** This is by design.
  If CData's connector framework expects the token to rotate on refresh, it
  will still work — the rotation just doesn't change the value.
- **`API-Key` value is not validated** by the eMoney mock. Real eMoney
  validates this against the per-integration issued key. In production,
  CData must store the issued key in the connector profile.
- **Regenerating the world.** A small admin script (`POST /admin/regenerate`)
  rebuilds the synthetic dataset from a deterministic seed. The READ_TOKEN
  does NOT change on regen — only the underlying data. CData doesn't need to
  refresh tokens after a regen.
- **OpenAPI.** `…/openapi.json` is the authoritative schema source. All five
  vendor sections plus the three token endpoints are documented there.
- **CORS.** Not enabled. If CData runs in a browser context, talk to the
  backend owner — it's a one-line FastAPI middleware to add.

---

## 8. Smoke-checking the deployment

The repo includes `scripts/smoke_test.py` that hits every endpoint
(including the three token endpoints) with the right auth shape per vendor
and reports PASS/FAIL per endpoint. The CData team can use the same script
to validate connectivity from their environment:

```bash
# Need .tokens.local at the repo root with READ_TOKEN= and ADMIN_TOKEN=
python scripts/smoke_test.py https://connect-ai-demo-3uvdpofnea-uc.a.run.app
```

Expected: 58/58 PASS.
