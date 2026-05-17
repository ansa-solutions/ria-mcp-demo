"""Pure functions: canonical entities → Orion response shapes.

ID strategy: Orion uses integers. We assign deterministic ints based on
insertion order in the snapshot. The mapping is rebuilt at swap time.

Discrepancies applied here:
- Smith Family IRA (acct-smith-ira): subtract SMITH_DISCREPANCY_ORION_MINUS
  from the reported value (pending dividend not yet posted to Orion).
- Rodriguez joint-inherited (acct-rodriguez-joint-inherited): reported as
  Closed even though canonical truth is Active. Schwab still reports it Active.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from ..datastore import Datastore
from ..models import orion as oo
from ..services import heroes


# Base offsets — make IDs visibly distinct per entity type for easy debugging.
HOUSEHOLD_ID_BASE = 1000
ACCOUNT_ID_BASE = 5000
REGISTRATION_ID_BASE = 7000
ASSET_ID_BASE = 9000
TXN_ID_BASE = 200_000


def household_int_id(ds: Datastore, canonical_id: str) -> int:
    if canonical_id not in ds.households:
        raise KeyError(canonical_id)
    return HOUSEHOLD_ID_BASE + list(ds.households.keys()).index(canonical_id) + 1


def household_from_int(ds: Datastore, int_id: int) -> str | None:
    idx = int_id - HOUSEHOLD_ID_BASE - 1
    keys = list(ds.households.keys())
    if 0 <= idx < len(keys):
        return keys[idx]
    return None


def account_int_id(ds: Datastore, canonical_id: str) -> int:
    if canonical_id not in ds.accounts:
        raise KeyError(canonical_id)
    return ACCOUNT_ID_BASE + list(ds.accounts.keys()).index(canonical_id) + 1


def account_from_int(ds: Datastore, int_id: int) -> str | None:
    idx = int_id - ACCOUNT_ID_BASE - 1
    keys = list(ds.accounts.keys())
    if 0 <= idx < len(keys):
        return keys[idx]
    return None


def advisor_int_id(ds: Datastore, canonical_id: str) -> int:
    if canonical_id not in ds.advisors:
        raise KeyError(canonical_id)
    return 400 + list(ds.advisors.keys()).index(canonical_id) + 1


def _latest_balance(ds: Datastore, account_id: str) -> float:
    daily = ds.daily_balances.get(account_id, {})
    if not daily:
        return 0.0
    return float(daily[max(daily.keys())]["marketValue"])


# ----- Discrepancy adjustments at the Orion layer -----

def orion_account_value(ds: Datastore, account: dict) -> float:
    """Latest balance with the Smith discrepancy applied."""
    base = _latest_balance(ds, account["id"])
    if account["id"] == heroes.SMITH_DISCREPANCY_ACCOUNT_ID:
        return round(base - heroes.SMITH_DISCREPANCY_ORION_MINUS, 2)
    return round(base, 2)


def orion_account_status(account: dict) -> str:
    """Return 'Closed' for the Rodriguez discrepancy account; canonical otherwise."""
    if account["id"] == heroes.RODRIGUEZ_DISCREPANCY_ACCOUNT_ID:
        return "Closed"
    return account["status"]


# ----- Portfolio -----

def portfolio_client(ds: Datastore, hh: dict) -> oo.PortfolioClient:
    advisor = ds.advisors[hh["primaryAdvisorId"]]
    primaries = [c for c in ds.clients.values()
                 if c["householdId"] == hh["id"] and c["role"] == "Primary"]
    primary = primaries[0] if primaries else None
    # Orion's "value" is the household's portfolio value — apply discrepancies.
    total = 0.0
    for acct_id in ds.accounts_by_household.get(hh["id"], []):
        acct = ds.accounts[acct_id]
        if orion_account_status(acct) == "Closed":
            continue
        total += orion_account_value(ds, acct)
    last_updated = (
        datetime.combine(date.today(), datetime.min.time(), tzinfo=timezone.utc)
        - timedelta(hours=7)
    )
    return oo.PortfolioClient(
        id=household_int_id(ds, hh["id"]),
        name=hh["name"],
        firstName=primary["firstName"] if primary else None,
        lastName=primary["lastName"] if primary else None,
        rep=oo.RepView(
            id=advisor_int_id(ds, advisor["id"]),
            name=advisor["name"],
        ),
        address1=hh["address"]["street"],
        city=hh["address"]["city"],
        state=hh["address"]["state"],
        zip=hh["address"]["zip"],
        value=round(total, 2),
        isActive=True,
        lastUpdated=last_updated,
    )


def portfolio_registration(ds: Datastore, hh: dict) -> oo.PortfolioRegistration:
    """One synthetic Registration per Household.

    Real Orion separates Registration (a tax-status grouping) from Account, but
    for the demo we collapse to one registration per household.
    """
    return oo.PortfolioRegistration(
        id=REGISTRATION_ID_BASE + list(ds.households.keys()).index(hh["id"]) + 1,
        clientId=household_int_id(ds, hh["id"]),
        registrationType="Composite",
        name=f"{hh['name']} — Composite Registration",
        accountCount=len(ds.accounts_by_household.get(hh["id"], [])),
    )


def portfolio_account(ds: Datastore, account: dict) -> oo.PortfolioAccount:
    hh_int = household_int_id(ds, account["householdId"])
    reg_int = REGISTRATION_ID_BASE + list(ds.households.keys()).index(account["householdId"]) + 1
    status = orion_account_status(account)
    value = orion_account_value(ds, account) if status == "Active" else 0.0
    return oo.PortfolioAccount(
        id=account_int_id(ds, account["id"]),
        clientId=hh_int,
        registrationId=reg_int,
        name=f"{account['accountType']} — {account['custodialAccountNumber']}",
        custodialAccountNumber=account["custodialAccountNumber"],
        custodian=account["custodian"],
        accountType=account["accountType"],
        value=value,
        isActive=(status == "Active"),
        status=status,  # type: ignore[arg-type]
        feeSchedulePct=account["feeSchedulePct"],
    )


def portfolio_asset(ds: Datastore, holding: dict) -> oo.PortfolioAsset:
    acct_int = account_int_id(ds, holding["accountId"])
    # Use current symbol price if known; otherwise fall back to averageCost.
    from ..services.pricing import SYMBOL_UNIVERSE
    price = next((s.price for s in SYMBOL_UNIVERSE if s.symbol == holding["symbol"]),
                 holding["averageCost"])
    market_value = holding["quantity"] * price
    return oo.PortfolioAsset(
        id=ASSET_ID_BASE + list(ds.holdings.keys()).index(holding["id"]) + 1,
        accountId=acct_int,
        symbol=holding["symbol"],
        cusip=holding["cusip"],
        description=holding["description"],
        assetClass=holding["assetClass"],
        quantity=holding["quantity"],
        value=round(market_value, 2),
        asOfDate=holding["asOfDate"],
    )


def portfolio_transaction(ds: Datastore, txn: dict) -> oo.PortfolioTransaction:
    return oo.PortfolioTransaction(
        id=TXN_ID_BASE + list(ds.transactions.keys()).index(txn["id"]) + 1,
        accountId=account_int_id(ds, txn["accountId"]),
        tradeDate=txn["tradeDate"],
        settlementDate=txn["settlementDate"],
        type=txn["type"],
        symbol=txn.get("symbol"),
        amount=txn["netAmount"],
        quantity=txn.get("quantity"),
        price=txn.get("price"),
        description=txn["description"],
    )


# ----- Reference data -----

def custodians_simple() -> list[oo.CustodianRow]:
    return [
        oo.CustodianRow(id=1, name="Charles Schwab", code="SCH"),
        oo.CustodianRow(id=2, name="Pershing", code="PER"),
    ]


def representatives(ds: Datastore) -> list[oo.RepView]:
    return [
        oo.RepView(id=advisor_int_id(ds, a["id"]), name=a["name"])
        for a in ds.advisors.values()
    ]


# ----- Billing -----

def billing_schedules() -> list[oo.BillingSchedule]:
    return [
        oo.BillingSchedule(id=101, name="Platinum Tier", feePct=0.0080, tier="Platinum"),
        oo.BillingSchedule(id=102, name="Gold Tier", feePct=0.0090, tier="Gold"),
        oo.BillingSchedule(id=103, name="Silver Tier", feePct=0.0100, tier="Silver"),
        oo.BillingSchedule(id=104, name="Bronze Tier", feePct=0.0110, tier="Bronze"),
    ]


def _grand_marketvalue_for_active(ds: Datastore) -> float:
    total = 0.0
    for acct in ds.accounts.values():
        if orion_account_status(acct) != "Active":
            continue
        total += orion_account_value(ds, acct)
    return round(total, 2)


def billing_instances(ds: Datastore, today: date) -> list[oo.BillingInstance]:
    qtr_start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)
    qtr_end = (qtr_start.replace(month=qtr_start.month + 3) - timedelta(days=1)
               if qtr_start.month <= 9
               else date(qtr_start.year, 12, 31))
    return [
        oo.BillingInstance(
            id=221,
            nickName=f"Q{((qtr_start.month - 1) // 3) + 1} {qtr_start.year} Forecast",
            statusValue="Not Generated",
            runForGroup="All Households",
            runForAccounts="Active Accounts",
            billType="Renewal",
            isMockBill=True,
            periodStart=None,
            periodEnd=None,
            householdCount=len(ds.households),
            marketValue=0.0,
            balanceDue=0.0,
            createdDate=today,
            createdBy="Sarah.Chen",
            hasValidBills=False,
            asOfDate=datetime.combine(qtr_end, datetime.min.time(), tzinfo=timezone.utc),
        ),
        oo.BillingInstance(
            id=220,
            nickName=f"Q{((qtr_start.month - 1) // 3)} {qtr_start.year} Actual",
            statusValue="Generated",
            runForGroup="All Households",
            runForAccounts="Active Accounts",
            billType="Renewal",
            isMockBill=False,
            periodStart=qtr_start - timedelta(days=92),
            periodEnd=qtr_start - timedelta(days=1),
            householdCount=len(ds.households),
            marketValue=_grand_marketvalue_for_active(ds),
            balanceDue=round(_grand_marketvalue_for_active(ds) * 0.0095 / 4.0, 2),
            createdDate=today - timedelta(days=30),
            createdBy="Sarah.Chen",
            hasValidBills=True,
            asOfDate=datetime.combine(qtr_start - timedelta(days=1),
                                      datetime.min.time(), tzinfo=timezone.utc),
        ),
    ]


def billing_client_list(ds: Datastore) -> list[oo.BillingClientListRow]:
    out: list[oo.BillingClientListRow] = []
    for hh_id, hh in ds.households.items():
        mv = 0.0
        fee_pct = 0.0
        active_count = 0
        for acct_id in ds.accounts_by_household.get(hh_id, []):
            acct = ds.accounts[acct_id]
            if orion_account_status(acct) != "Active":
                continue
            mv += orion_account_value(ds, acct)
            fee_pct += acct["feeSchedulePct"]
            active_count += 1
        avg_fee = (fee_pct / active_count) if active_count else 0.0
        out.append(oo.BillingClientListRow(
            clientId=household_int_id(ds, hh_id),
            clientName=hh["name"],
            marketValue=round(mv, 2),
            fee=round(mv * avg_fee / 4.0, 2),
        ))
    return out
