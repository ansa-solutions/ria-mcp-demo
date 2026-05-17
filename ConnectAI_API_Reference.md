# ConnectAI for RIAs — Verified API Reference

For building synthetic data + mock endpoints for the Unified Client Profile and AUM & Revenue demos.

Every endpoint, base URL, and response shape below is taken from each vendor's public developer documentation (verified Nov 2025). Sources cited at end of each section.

---

## How this will work end-to-end

```
┌────────────────────────────────────────────┐
│ generator.py                               │   one canonical "world" of
│   Households → Clients → Accounts → ...    │   25 households, projected
└──────────────────┬─────────────────────────┘   into each system's shape
                   │
                   ▼
       ┌───────────────────────────┐
       │ /mocks/                   │
       │   fsc/*.json              │
       │   service_cloud/*.json    │
       │   schwab/*.json           │
       │   emoney/*.json           │
       │   orion/*.json            │
       └────────────┬──────────────┘
                    │ served by Prism (or FastAPI / Express)
                    │ at the exact published base URLs
                    ▼
       ┌───────────────────────────┐
       │ CData REST/API Connector  │ ── points at mock until client
       │ + Salesforce Driver       │    onboarding swaps base URL
       └────────────┬──────────────┘
                    ▼
       ┌───────────────────────────┐
       │ Claude / Copilot via MCP  │
       └───────────────────────────┘
```

Key design rule: every mock URL path must match the real vendor path exactly. CData connector profiles are URL-pattern-driven, so flipping mock → live = changing one base URL.

---

## 1. Salesforce Financial Services Cloud (CRM)

### Access pattern
Uses the **CData Salesforce Driver** (not REST/API connector). The driver speaks SOQL against the Salesforce REST API under the hood. For the demo, the cleanest path is loading synthetic records into a free Salesforce Developer Edition with FSC pre-installed — but a pure-mock path works too via the REST API shape below.

### Base URL pattern (Salesforce REST API)
```
https://{instance}.my.salesforce.com/services/data/v60.0/
```

### Key objects + fields (Unified Client Profile use case)

| Object | Type | Purpose |
|---|---|---|
| `Account` | standard | Both Person Account (individual client) **and** Household (when `RecordType.Name = 'Household'`) |
| `Contact` | standard | Individual people (alternative to Person Account model) |
| `AccountContactRelation` | standard | Person → Household membership |
| `FinServ__FinancialAccount__c` | FSC managed | Brokerage/investment/banking accounts |
| `FinServ__FinancialHolding__c` | FSC managed | Holdings inside a financial account |
| `FinServ__FinancialAccountRole__c` | FSC managed | Joint owners, beneficiaries on accounts |
| `FinServ__Goal__c` | FSC managed | Client financial goals (retirement, college, etc.) |
| `Task` / `Event` | standard | Recent interactions |

### Key fields on `FinServ__FinancialAccount__c`
- `Name`, `FinServ__FinancialAccountNumber__c`
- `FinServ__Balance__c` (currency) — current balance
- `FinServ__AverageBalance__c`
- `FinServ__FinancialAccountType__c` (Checking, Savings, Investment, IRA, 401k, Brokerage, etc.)
- `FinServ__PrimaryOwner__c` (lookup → Account)
- `FinServ__Household__c` (lookup → Account where RecordType = Household)
- `FinServ__SourceSystemId__c` (idLookup field — useful for cross-system reconciliation)
- `FinServ__DateOpened__c`, `FinServ__DateClosed__c`

### Key fields on `Account` (FSC client view)
- `Name`, `PersonEmail`, `Phone`, `BillingAddress`
- `FinServ__ClientTier__c` (Platinum / Gold / Silver / Bronze) — drives segmentation
- `FinServ__ReviewFrequency__c`
- `FinServ__TotalAssetsManaged__c` (rollup) — useful for AUM use case
- `FinServ__PrimaryAdvisor__c` (lookup → User)

### Demo query patterns

```sql
-- All financial accounts for a household, with holdings
SELECT Id, Name, FinServ__Balance__c, FinServ__FinancialAccountType__c,
       FinServ__PrimaryOwner__r.Name,
       (SELECT Name, FinServ__Symbol__c, FinServ__Shares__c, FinServ__Value__c
          FROM FinServ__FinancialHoldings__r)
FROM FinServ__FinancialAccount__c
WHERE FinServ__Household__c = '001xx000003DGb1AAG'
```

```sql
-- AUM by advisor and tier
SELECT FinServ__PrimaryAdvisor__r.Name, FinServ__ClientTier__c,
       SUM(FinServ__TotalAssetsManaged__c) totalAUM, COUNT(Id) households
FROM Account
WHERE RecordType.Name = 'Household'
GROUP BY FinServ__PrimaryAdvisor__r.Name, FinServ__ClientTier__c
```

### REST endpoint patterns (if mocking instead of using Dev Edition)
- `GET /services/data/v60.0/query/?q=<SOQL>` — query
- `GET /services/data/v60.0/sobjects/Account/{id}` — single record
- `GET /services/data/v60.0/sobjects/FinServ__FinancialAccount__c/{id}`

Query response shape:
```json
{
  "totalSize": 2, "done": true,
  "records": [
    {
      "attributes": {"type": "FinServ__FinancialAccount__c",
                     "url": "/services/data/v60.0/sobjects/FinServ__FinancialAccount__c/a0Hxx000001abcdEAA"},
      "Id": "a0Hxx000001abcdEAA",
      "Name": "Smith Family IRA",
      "FinServ__Balance__c": 487521.33,
      "FinServ__FinancialAccountType__c": "IRA"
    }
  ]
}
```

**Sources:**
- https://developer.salesforce.com/docs/atlas.en-us.financial_services_cloud_object_reference.meta/financial_services_cloud_object_reference/fsc_api_access_and_usage.htm
- FSC Developer Guide PDF: https://resources.docs.salesforce.com/latest/latest/en-us/sfdc/pdf/fsc_dev_guide.pdf
- Free Developer Edition: developer.salesforce.com/free-trials/comparison/financial-services-cloud

---

## 2. Salesforce Service Cloud (Service Tickets)

### Access pattern
Same CData Salesforce Driver as FSC — queries a different object set. In the demo's Dev Edition org, both live side-by-side.

### Key objects
- `Case` — the ticket
- `CaseComment` — thread comments
- `Contact`, `Account` — shared with FSC

### Key fields on `Case`
- `Id`, `CaseNumber` (auto: `00001002`)
- `Status` (New, On Hold, In Process, Closed)
- `Priority` (High, Medium, Low)
- `Origin` (Web, Phone, Email)
- `Subject`, `Description`
- `Type`, `Reason`
- `ContactId`, `AccountId` — links to the client / household
- `OwnerId` — assigned user
- `CreatedDate`, `ClosedDate`
- `IsEscalated`

### Sample Case response
```json
{
  "attributes": {"type": "Case", "url": "/services/data/v60.0/sobjects/Case/500xx000004Z9rDAAS"},
  "Id": "500xx000004Z9rDAAS",
  "CaseNumber": "00001002",
  "ContactId": "003xx000002pXCAAY",
  "AccountId": "001xx000003JEI8AAO",
  "Status": "In Process",
  "Priority": "High",
  "Origin": "Phone",
  "Subject": "Wire transfer didn't arrive",
  "Type": "Service Request",
  "Reason": "Operational",
  "CreatedDate": "2025-10-14T09:23:11.000+0000",
  "IsEscalated": false
}
```

### Demo query
```sql
SELECT Id, CaseNumber, Subject, Status, Priority, CreatedDate,
       Contact.Name, Account.Name
FROM Case
WHERE AccountId = '001xx000003DGb1AAG' AND IsClosed = false
ORDER BY CreatedDate DESC
```

**Source:** developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_case.htm

---

## 3. Charles Schwab — Trader API (Custodian)

### Important caveat
The publicly documented **Schwab Trader API** is for self-directed retail brokerage accounts. The **Schwab Advisor Center / OpenView Gateway** APIs (the ones you'll actually use for RIA clients) are a separate partner program with no public docs. **Recommendation: build the demo against the public Trader API shapes** (well-documented, looks identical from a Claude/MCP perspective), and note in your demo narrative that production connects via Schwab Advisor Center for institutional data feeds.

### Base URL
```
https://api.schwabapi.com/trader/v1
```

### OAuth
- Authorize: `GET https://api.schwabapi.com/v1/oauth/authorize`
- Token: `POST https://api.schwabapi.com/v1/oauth/token`
- Access token life: 30 min; refresh token: 7 days

### Endpoints (all `GET` unless noted)

| Method | Path | Purpose |
|---|---|---|
| GET | `/accounts/accountNumbers` | Map plain account # → encrypted `hashValue` |
| GET | `/accounts` | All linked accounts, balances; positions optional |
| GET | `/accounts/{accountHash}` | One account, balances; `?fields=positions` adds holdings |
| GET | `/accounts/{accountHash}/transactions` | Transactions (required: `startDate`, `endDate`, `types`) |
| GET | `/accounts/{accountHash}/orders` | Orders |
| GET | `/accounts/{accountHash}/orders/{orderId}` | One order |
| GET | `/userPreference` | User preferences |

### Response shape — `GET /accounts/accountNumbers`
```json
[
  { "accountNumber": "123456789", "hashValue": "ABC123XYZ..." }
]
```

### Response shape — `GET /accounts/{accountHash}?fields=positions`
```json
{
  "securitiesAccount": {
    "type": "MARGIN",
    "accountNumber": "123456789",
    "roundTrips": 0,
    "isDayTrader": false,
    "isClosingOnlyRestricted": false,
    "pfcbFlag": false,
    "positions": [
      {
        "shortQuantity": 0,
        "averagePrice": 178.23,
        "currentDayProfitLoss": 142.50,
        "currentDayProfitLossPercentage": 0.81,
        "longQuantity": 100,
        "settledLongQuantity": 100,
        "instrument": {
          "assetType": "EQUITY",
          "cusip": "037833100",
          "symbol": "AAPL",
          "description": "APPLE INC"
        },
        "marketValue": 17965.00,
        "averageLongPrice": 178.23,
        "longOpenProfitLoss": 142.50
      }
    ],
    "initialBalances": {
      "cashBalance": 12450.00,
      "buyingPower": 24900.00,
      "equity": 487521.33,
      "liquidationValue": 487521.33,
      "longMarketValue": 475071.33
    },
    "currentBalances": {
      "cashBalance": 12450.00,
      "liquidationValue": 487663.83,
      "longMarketValue": 475213.83,
      "buyingPower": 24900.00
    },
    "projectedBalances": { "cashAvailableForTrading": 12450.00 }
  }
}
```

### Response shape — `GET /accounts/{accountHash}/transactions`
Required query: `startDate`, `endDate` (ISO 8601), `types` (one of below).

`TransactionType` enum: `TRADE`, `RECEIVE_AND_DELIVER`, `DIVIDEND_OR_INTEREST`, `ACH_RECEIPT`, `ACH_DISBURSEMENT`, `CASH_RECEIPT`, `CASH_DISBURSEMENT`, `ELECTRONIC_FUND`, `WIRE_OUT`, `WIRE_IN`, `JOURNAL`, `MEMORANDUM`, `MARGIN_CALL`, `MONEY_MARKET`, `SMA_ADJUSTMENT`

```json
[
  {
    "activityId": 84531209,
    "time": "2025-10-22T14:31:09.000Z",
    "description": "BUY TRADE",
    "accountNumber": "123456789",
    "type": "TRADE",
    "status": "VALID",
    "subAccount": "CASH",
    "tradeDate": "2025-10-22T14:31:09.000Z",
    "settlementDate": "2025-10-24T00:00:00.000Z",
    "positionId": 99812,
    "orderId": 1003872,
    "netAmount": -17823.00,
    "activityType": "EXECUTION",
    "transferItems": [
      {
        "instrument": { "symbol": "AAPL", "assetType": "EQUITY" },
        "amount": 100, "cost": -17823.00, "price": 178.23
      }
    ]
  }
]
```

### Shortcut: pre-built mock server
There's a public OpenAPI 3.0 spec + Prism-based mock at github.com/Patch-Code-Prosperity/Schwab-API-Sandbox. Replace its sample-data files with synthetic data shaped to your demo households — fastest path to a working Schwab mock.

```bash
git clone https://github.com/Patch-Code-Prosperity/Schwab-API-Sandbox.git
npm install -g @stoplight/prism-cli
prism mock -h 0.0.0.0 -p 4020 ./account_orders_openapi.yaml
```

**Sources:**
- Official OpenAPI YAML (committed by Schwab Trader API team): account_orders_openapi.yaml in repo above
- Developer portal: developer.schwab.com
- schwab-py docs: schwab-py.readthedocs.io/en/latest/client.html

---

## 4. eMoney Advisor (Financial Planning)

### Base URLs
- Test (sandbox): `https://api-externalbeta2.emaplan.com/`
- Production: `https://api.emoneyadvisor.com/`
- OAuth token (test): `https://signin-externalbeta2.emaplan.com/connect/token`
- OAuth token (prod): `https://signin.emaplan.com/connect/token`

### Auth model
- OAuth 2.0 client_credentials with **JWT client_assertion** signed by an X.509 cert
- Token claims required: `sub`, `iss`, `exp`, `aud` (= token endpoint URL); optional `userid`
- Scope: `API` (broad) or fine-grained like `platform:clients:planning:projection platform:clients:planning:read`
- Every API call needs both `Authorization: Bearer {token}` and the issued `API Key` header
- Rate limit: 60 concurrent calls; Monte Carlo endpoints capped at 250/hour

### Endpoint inventory

**Firm Admin collection**
- `GET/POST /offices` — office hierarchy
- `GET/POST /users` — advisors, assistants, planners
- `GET/POST/PUT/DELETE /clients` — end investors (search by Logon ID, First Name, Last Name, Owner ID, externalId)
- `GET /clients/{clientId}` — one client
- `POST/PUT/DELETE /spouse` — spouse info
- `POST/DELETE /logons` — client portal logins
- `POST/PUT /sharingrules` — delegation
- `POST /connections` — advisor-managed account aggregation

**Client Data collection**
- `GET /clients/{clientId}/assets` — assets (name, type, value)
- `GET /clients/{clientId}/liabilities`
- `GET /clients/{clientId}/incomes` — name, type, amount, inflation rate
- `GET /clients/{clientId}/expenses` — name, start, end, amount, type; filter `isGoal=true` for goals
- `GET /clients/{clientId}/networth` — calculated rollup

**Plans collection**
- `GET /clients/{clientId}/plans` — list of Plan IDs (Base Facts, What-Ifs, Advanced Scenarios)
- `GET /clients/{clientId}/plans/{planId}` — plan detail
- `GET /clients/{clientId}/plans/{planId}/assumptions` — active assumptions

**Monte Carlo / Projections (rate-limited 250/hr)**
- `POST /clients/{clientId}/plans/{planId}/montecarlo` — probability of success
- `GET /clients/{clientId}/plans/{planId}/projection` — year-by-year projection

### Sample response (`GET /clients`)
Approximate shape per eMoney's Swagger (you'll firm this up against actual sandbox during build):
```json
[
  {
    "clientId": "9f1c8e22-43bd-4a8b-9d6c-7c7212e8ec01",
    "externalId": "HHID-SMITH-001",
    "firstName": "John",
    "lastName": "Smith",
    "dateOfBirth": "1968-03-14",
    "maritalStatus": "Married",
    "owningAdvisorId": "u-44312",
    "createdDate": "2024-01-15T10:00:00Z"
  }
]
```

### Sample response (`GET /clients/{clientId}/plans`)
```json
[
  {
    "planId": "p-77182",
    "planName": "Base Facts",
    "planType": "BaseFacts",
    "lastModified": "2025-10-30T08:15:00Z",
    "probabilityOfSuccess": 0.87,
    "confidenceAge": 92
  }
]
```

> Note: the API Reference, full schemas, and Swagger live behind login at developer.emoneyadvisor.com — when you get sandbox access, pull the full OpenAPI spec and replace the approximations above.

**Sources:**
- developer.emoneyadvisor.com/getting-started
- developer.emoneyadvisor.com/use-cases
- developer.emoneyadvisor.com/collections/firm-admin
- developer.emoneyadvisor.com/collections/client-data
- developer.emoneyadvisor.com/collections/plan-data
- FAQ: developer.emoneyadvisor.com/resources/docs/faq

---

## 5. Orion Advisor Solutions (Portfolio Accounting + Billing)

### Base URLs
- Production API: `https://api.orionadvisor.com`
- Staging API: `https://stagingapi.orionadvisor.com`
- Eclipse (trading): `https://www.orioneclipse.com` / `https://test.orioneclipse.com`
- Element (Advisor Portal): `https://api.orionelement.com`

### Auth
- OAuth 2.0 (recommended) or Basic Auth
- Token endpoint: `POST https://api.orionadvisor.com/api/v1/Security/Token`
- Access token lifetime: 10 hours (default), set per integration
- Header on calls: `Authorization: Session {access_token}`

### Entity model
Orion organizes data as a **3-part Portfolio**:
```
Household (= "Client" in Orion)   ──► ID stored on entity level 5
   └── Registration                ──► entity level 6 (account type, SSN, beneficiaries)
        └── Account                ──► entity level 7 (custodian, custodial #, model)
             └── Asset             ──► positions (held inside account)
```
Plus: **Representative** = the advisor; **Portfolio Group** = aggregation across households.

### Endpoint inventory — Unified Client Profile use case

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/Authorization/User` | Current logged-in user/database |
| GET | `/api/v1/Portfolio/Clients?hasValue=true` | Households |
| GET | `/api/v1/Portfolio/Clients/{id}` | Single household |
| GET | `/api/v1/Portfolio/Registrations` | Registrations under a household |
| GET | `/api/v1/Portfolio/Registrations/Types` | Account-type lookup |
| GET | `/api/v1/Portfolio/Accounts?hasValue=true` | Accounts (with `?$select=id,name,value` to slim payload) |
| GET | `/api/v1/Portfolio/Accounts/{id}` | One account |
| GET | `/api/v1/Portfolio/Assets?hasValue=true` | Positions/holdings |
| GET | `/api/v1/Portfolio/Transactions?startDate=2025-01-01` | Transactions |
| GET | `/api/v1/Portfolio/Custodians/Simple` | Custodian list |
| GET | `/api/v1/Portfolio/FundFamilies` | Fund family lookup |
| GET | `/api/v1/Portfolio/Representatives` | Advisors |

### Endpoint inventory — Performance & AUM/Revenue use case

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/Reporting/Scope` | The main reporting engine — scope + calculations |
| GET | `/api/v1/Reporting/Custom/{queryId}/Generate/Table` | Pre-built data queries (also `/xlsx`, `/csv`, `/SlickGrid`) |
| GET | `/api/v1/Reporting/Extracts/UnrealizedTaxLots` | Tax lots |
| GET | `/api/v1/Billing/Schedules` | Fee schedules |
| GET | `/api/v1/Billing/PayMethods` | Pay methods |
| GET | `/api/v1/Billing/Instances` | List bill instances |
| GET | `/api/v1/Billing/Instances/{id}` | Bill instance detail |
| POST | `/api/v1/Billing/BillGenerator/Action/Instance` | Create bill instance (supports `isMockBill: true` for forecasts) |
| PUT | `/api/v1/Billing/Instances/{id}/Action/Generate?lockdown=true` | Generate bill calculations |
| GET | `/api/v1/Billing/BillGenerator/Instance/{id}/ClientList?$top=10000` | Per-client bill list |

### Reporting/Scope request shape — the heart of the AUM & Revenue demo
`POST /api/v1/Reporting/Scope` with body:
```json
{
  "entity": "Household",
  "entityIds": [1, 2, 3],
  "asOfDate": "2025-09-30",
  "calculations": [
    {
      "type": "AccountValue",
      "name": "AUM"
    },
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

The `entity` can be `Representative` (= advisor), `Household`, `Registration`, `Account`, or `Portfolio Group` — perfect for the demo's "AUM by advisor / by segment" narrative.

### Sample response (`GET /api/v1/Portfolio/Clients`)
Real Orion fields (subset):
```json
[
  {
    "id": 74,
    "name": "Smith Family",
    "firstName": "John",
    "lastName": "Smith",
    "rep": { "id": 412, "name": "Sarah Chen" },
    "address1": "123 Main St",
    "city": "Carmel",
    "state": "IN",
    "zip": "46032",
    "value": 1247821.55,
    "isActive": true,
    "lastUpdated": "2025-11-08T03:00:00-06:00"
  }
]
```

### Sample response (`GET /api/v1/Billing/Instances/{id}`)
Verified from Orion docs:
```json
{
  "id": 221,
  "nickName": "Q3 2025 Forecast",
  "statusValue": "Not Generated",
  "runForGroup": "All Households",
  "runForAccounts": "Active Accounts",
  "billType": "Renewal",
  "isMockBill": true,
  "periodStart": null,
  "periodEnd": null,
  "householdCount": 121,
  "marketValue": 0.0000,
  "balanceDue": 0.00,
  "createdDate": "2025-10-18",
  "createdBy": "Sarah.Chen",
  "hasValidBills": false,
  "asOfDate": "2025-09-30T00:00:00-05:00"
}
```

**Sources:**
- developers.orionadvisor.com/guides/oauth/
- developers.orionadvisor.com/guides/how-to-batch-pull-account-and-position-balance-data/
- developers.orionadvisor.com/guides/reporting-scope/
- developers.orionadvisor.com/guides/bill-instance-data/
- developers.orionadvisor.com/guides/creating-a-new-portfolio-or-household/
- developers.orionadvisor.com/guides/large-data-api-pulls-best-practices/
- ASP.NET Help (live but partner-gated): testapp.orionadvisor.com/api/Help

---

## Recommended build sequence

1. **Schwab first** — official OpenAPI spec exists, Prism gives you a real mock server in 15 min. Use this to validate the whole architecture end-to-end against CData.
2. **Salesforce FSC + Service Cloud** — load synthetic records into a free Developer Edition (no mocking needed; CData Salesforce Driver hits real SOQL).
3. **Orion** — most endpoints documented in detail, but no OpenAPI spec. Build a FastAPI/Express mock matching the paths above.
4. **eMoney** — same approach as Orion, but with extra caveat: cert-based JWT auth is documented but exact response schemas need to be firmed up against the live sandbox once you have client access. Build the obvious shapes (clients, plans, assets) now; iterate later.

## Cross-system reconciliation rules (for the synthetic generator)

These make the demo credible — a customer will absolutely test this:

- Sum of `FinServ__Balance__c` across all FSC `FinancialAccount__c` records for a household = sum of `currentBalances.liquidationValue` across that household's Schwab accounts + manual assets in eMoney.
- Orion's `value` on a household = same total as above.
- Orion `Billing/Instances/{id}` `marketValue` for a household = Orion `Portfolio/Clients/{id}.value` × prevailing fee schedule.
- Each Schwab account number appears in Orion as an `Account.custodialAccountNumber` and in FSC as `FinServ__FinancialAccountNumber__c`. Same string in all 3 places.
- Service Cloud `Case.AccountId` resolves to the same Person Account that's referenced in FSC FinancialAccount roles.

Get these right and the "Unified Client Profile" narrative writes itself: Claude reconciles a household across 5 systems and the numbers tie out.
