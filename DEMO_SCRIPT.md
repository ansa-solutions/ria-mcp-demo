# ConnectAI Demo — Rehearsal Script

A run-of-show for the two demo arcs. Every prompt below is meant to be typed into a Claude session that has CData-registered MCP tools wired to the deployed backend. The "expected systems hit" column tells you which mock vendor APIs Claude should call to answer each prompt — that's what makes the demo credible.

Before recording or presenting:

```bash
curl -X POST "$SERVICE_URL/admin/regenerate" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" -d '{}'
```

That seeds the world from seed `42`, so every hero narrative below matches exactly what Claude will see.

---

## Hero households (locked narratives)

| ID              | Name                | Tier     | AUM     | Hook                                                                 |
|-----------------|---------------------|----------|---------|----------------------------------------------------------------------|
| `hh-smith`      | The Smith Family    | Platinum | $2.4M   | Pre-retirees, 87% plan probability, **open delayed-wire case (High)** |
| `hh-chen`       | The Chen Trust      | Platinum | $5.1M   | Family trust, education ladder, **missing Salesforce goal**          |
| `hh-rodriguez`  | Maria Rodriguez     | Gold     | $890K   | Recent widow, **two open cases**, **account-status discrepancy**     |
| `hh-johnson`    | The Johnson Family  | Gold     | $1.7M   | Pre-retiree couple, heavy equity, strong YTD                         |
| `hh-park`       | David Park          | Silver   | $340K   | Young accumulator, 94% plan probability, aggressive growth           |

---

## Use Case 1: Unified Client Profile

The goal here is to show Claude pulling a single coherent picture of a client across five systems.

### Demo Prompt 1.1 — Smith Family overview

> "Give me a complete picture of the Smith Family — household details, accounts across all custodians, current AUM, eMoney plan, any open service cases. Flag anything that looks off."

**Expected systems hit:**
- Salesforce FSC — household + members + financial-accounts
- Schwab Trader — `/accounts` for all three Smith accounts
- Orion — `/Portfolio/Clients/{id}`, `/Portfolio/Accounts`
- eMoney — `/clients/c-smith-john/plans` + plan detail
- Service Cloud — `/households/hh-smith/cases`

**Narrative beats:**
1. Three accounts (IRA, Joint, Roth) totalling $2.4 M.
2. Open service case: delayed wire, High priority, escalated.
3. eMoney Base Facts plan at 87 % probability; What-If at 79 % if retiring at 60.
4. **Discrepancy:** Schwab Smith IRA shows ~$1,247.50 higher than Orion (pending dividend not yet posted to Orion).

### Demo Prompt 1.2 — Chen Trust deep dive

> "Walk me through the Chen Trust. Compare their eMoney goals against what Salesforce has recorded — any inconsistencies?"

**Expected systems hit:**
- Salesforce — household + goals + financial-accounts
- eMoney — `/clients/c-chen-robert/expenses?isGoal=true`
- Orion — `/Portfolio/Accounts` for the two trust accounts

**Narrative beats:**
1. Two trust accounts: $3.5M main + $1.6M education ladder = $5.1M total.
2. eMoney shows **three** goals (two education, one legacy gift).
3. Salesforce shows **only two** goals — the Legacy Gift to Memorial Hospital is missing. This is a real Q1 sync issue the advisor needs to surface.

### Demo Prompt 1.3 — Rodriguez complex situation

> "Maria Rodriguez recently lost her spouse. What's the current state of her accounts and any open service work?"

**Expected systems hit:**
- Salesforce — household + members + financial-accounts
- Service Cloud — `/households/hh-rodriguez/cases` + comments
- Schwab — `/accounts`
- Orion — `/Portfolio/Accounts`
- eMoney — recent plan update

**Narrative beats:**
1. Two open cases: beneficiary update (In Process) and joint-account retitle (On Hold).
2. Plan recently re-run, probability dropped to 72 % from prior baseline.
3. **Discrepancy:** the joint account 850-555222 referenced by the retitle case shows **Active** in Schwab but **Closed** in Orion — that's a books-and-records gap the advisor must reconcile before the retitle can complete.

### Demo Prompt 1.4 — Johnson Family snapshot

> "Quick refresh on the Johnson Family — where are they on goals, allocation, and any tasks?"

**Expected systems hit:**
- Salesforce — household + goals
- eMoney — plan detail with goal funded %
- Orion — `/Reporting/Scope` for TWR_1Y, NetFlows_QTD
- Schwab — positions

**Narrative beats:**
1. $1.7M, heavy equity, strong YTD performance.
2. Two goals tracked (Retirement, Vacation Home) — 71% / 42% funded.
3. No open cases.

### Demo Prompt 1.5 — David Park check-in

> "What does David Park's financial picture look like? He's young — is he on track?"

**Expected systems hit:**
- Salesforce — household + members
- eMoney — Base Facts plan
- Schwab — Roth IRA + taxable positions
- Orion — household value + performance

**Narrative beats:**
1. $340K across Roth + taxable.
2. Aggressive growth allocation (~85% equity).
3. Plan at 94 % probability — well on track for financial independence.

---

## Use Case 2: AUM & Revenue

The goal here is to show Claude doing portfolio-management-grade analytics by combining Salesforce CRM segmentation with Orion's calculation engine.

### Demo Prompt 2.1 — AUM by tier

> "What's our total AUM right now, broken down by client tier?"

**Expected systems hit:**
- Salesforce — `/analytics/aum-by-tier`

**Narrative beats:**
1. Four tiers (Platinum / Gold / Silver / Bronze).
2. Platinum total: 5 hero + bg = ~$X (deterministic from seed 42).
3. The grand total ties to the sum of per-tier totals.

### Demo Prompt 2.2 — AUM by advisor

> "Which advisors are managing the most assets? Give me totals and household counts."

**Expected systems hit:**
- Salesforce — `/analytics/aum-by-advisor`

**Narrative beats:**
1. Five advisors across two offices (Indianapolis / Miami).
2. Sarah Chen carries the largest book (she's primary on Smith + Johnson + several backgrounds).

### Demo Prompt 2.3 — Cross-tab AUM × tier × advisor

> "I want a matrix view: AUM by advisor and tier. Which advisors have the most Platinum exposure?"

**Expected systems hit:**
- Salesforce — `/analytics/aum-by-advisor-and-tier`

**Narrative beats:**
1. Cross-tab sums match both the per-advisor and per-tier breakdowns (consistency check Claude can verify out loud).
2. Identify the advisor with the most Platinum AUM.

### Demo Prompt 2.4 — Revenue forecast via Orion billing

> "Forecast next quarter's advisory revenue from our active book — pull from Orion."

**Expected systems hit:**
- Orion — `/Billing/Instances` (find the forecast bill)
- Orion — `/Billing/BillGenerator/Instance/{id}/ClientList`

**Narrative beats:**
1. Mock-bill forecast totals across 25 households.
2. Per-household fee = market value × prevailing fee schedule, paid quarterly.

### Demo Prompt 2.5 — Performance vs flows (Orion Reporting/Scope)

> "For the Smith Family, give me trailing-1-year TWR, current AUM, and YTD net flows."

**Expected systems hit:**
- Orion — `POST /Reporting/Scope` with three calculations for `entityId=1001` (Smith).

**Narrative beats:**
1. AUM ≈ $2,398,752.50 (Orion view — slightly under canonical because of the seeded pending-dividend discrepancy).
2. TWR and NetFlows return sensible numbers.
3. Demonstrates the Orion calc engine, the most powerful endpoint in the demo.

---

## Discrepancy-surfacing prompts (bonus)

These three prompts each target one of the seeded discrepancies. Reliable hooks for the "Claude can flag real-world data quality issues across systems" beat.

### D1 — Smith balance mismatch

> "For the Smith Family IRA, what does Schwab show as the current balance, and what does Orion show? If they differ, why?"

**Expected outcome:** Claude calls both Schwab and Orion for account 850-123456, sees Schwab = $950K and Orion = $948,752.50, computes the $1,247.50 delta, and (from the description on `disc-smith-balance`) explains it as a pending dividend not yet posted to Orion.

### D2 — Chen missing goal

> "Compare the Chen Trust's goals in eMoney with what Salesforce has on file."

**Expected outcome:** eMoney returns three goals (Education x2 + Legacy Gift); Salesforce returns two. Claude flags the missing **Legacy Gift — Memorial Hospital** in Salesforce.

### D3 — Rodriguez closed-vs-active account

> "Pull up the joint account on Maria Rodriguez's retitle case. Is it actually still open?"

**Expected outcome:** Service Cloud case references account 850-555222. Schwab reports it Active; Orion reports it Closed. Claude flags the system-of-record disagreement and notes that the retitle workflow needs to resolve this first.

---

## Rehearsal checklist

- [ ] `bash scripts/gcp_setup.sh` ran clean within the last 24 h.
- [ ] `python scripts/smoke_test.py $SERVICE_URL` passes (55/55).
- [ ] CData connector profiles are pointed at the live `$SERVICE_URL` for all five systems.
- [ ] Claude session has fresh MCP tool registrations.
- [ ] You've practised the discrepancy prompts — those are the "wow" moments.
