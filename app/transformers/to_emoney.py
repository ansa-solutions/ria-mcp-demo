"""Pure functions: canonical entities → eMoney response shapes."""

from __future__ import annotations

from datetime import date

from ..datastore import Datastore
from ..models import emoney as em


def _plan_type(plan_name: str) -> str:
    if plan_name.startswith("What-If"):
        return "WhatIf"
    if plan_name.startswith("Advanced"):
        return "AdvancedScenario"
    return "BaseFacts"


def client_summary(client: dict) -> em.ClientSummary:
    return em.ClientSummary(
        clientId=client["id"],
        externalId=client["householdId"].upper().replace("HH-", "HHID-"),
        firstName=client["firstName"],
        lastName=client["lastName"],
        dob=client["dob"],
        maritalStatus=client["maritalStatus"],
        owningAdvisorId="u-44312",  # eMoney's owning-advisor IDs are opaque; constant per mock
    )


def client_detail(client: dict) -> em.ClientDetail:
    return em.ClientDetail(
        clientId=client["id"],
        externalId=client["householdId"].upper().replace("HH-", "HHID-"),
        firstName=client["firstName"],
        lastName=client["lastName"],
        dob=client["dob"],
        maritalStatus=client["maritalStatus"],
        owningAdvisorId="u-44312",
        email=client["email"],
        phone=client["phone"],
        employmentStatus=client["employmentStatus"],
        occupation=client.get("occupation"),
        createdDate=f"{client['dob']}T00:00:00Z",
    )


def _latest_balance(ds: Datastore, account_id: str) -> float:
    daily = ds.daily_balances.get(account_id, {})
    if not daily:
        return 0.0
    return float(daily[max(daily.keys())]["marketValue"])


def assets_for_client(ds: Datastore, client: dict) -> list[em.Asset]:
    """Each canonical Account owned by the client becomes one Asset."""
    household_id = client["householdId"]
    out: list[em.Asset] = []
    for acct_id in ds.accounts_by_household.get(household_id, []):
        acct = ds.accounts[acct_id]
        if acct["primaryOwnerId"] != client["id"] and client["id"] not in acct.get("secondaryOwnerIds", []):
            continue
        value = _latest_balance(ds, acct_id)
        out.append(em.Asset(
            name=f"{acct['accountType']} — {acct['custodialAccountNumber']}",
            type="Investment",
            value=round(value, 2),
            sourceSystemId=acct["custodialAccountNumber"],
        ))
    return out


def liabilities_for_client(ds: Datastore, client: dict) -> list[em.Liability]:
    # No canonical liability model; return empty in v1.
    return []


def incomes_for_client(ds: Datastore, client: dict) -> list[em.Income]:
    """Synthesize one income per client based on employment status."""
    if client["employmentStatus"] == "Retired":
        return [em.Income(
            name=f"Social Security — {client['firstName']}",
            type="PensionSocialSecurity",
            amount=42_000.0,
            inflationRate=0.02,
        )]
    salary = 180_000.0 if client.get("occupation") and "VP" in client["occupation"] else 120_000.0
    return [em.Income(
        name=f"Salary — {client['firstName']} {client['lastName']}",
        type="Salary",
        amount=salary,
        inflationRate=0.03,
    )]


def goal_expenses_for_client(ds: Datastore, client: dict) -> list[em.Expense]:
    """Plan goals expressed as eMoney goal-expenses (returned when isGoal=true)."""
    plan_ids = ds.plans_by_client.get(client["id"], [])
    out: list[em.Expense] = []
    seen_names: set[str] = set()
    for plan_id in plan_ids:
        plan = ds.plans[plan_id]
        # eMoney returns goals from the base-facts plan only for the goals endpoint.
        if _plan_type(plan["planName"]) != "BaseFacts":
            continue
        for g in plan["goals"]:
            if g["name"] in seen_names:
                continue
            seen_names.add(g["name"])
            out.append(em.Expense(
                name=g["name"],
                start=date.today().isoformat(),
                end=g["targetDate"],
                amount=g["targetAmount"],
                type=g["type"],
                isGoal=True,
            ))
    return out


def non_goal_expenses_for_client(ds: Datastore, client: dict) -> list[em.Expense]:
    """Baseline annual living expenses, one row per client."""
    return [em.Expense(
        name=f"Living Expenses — {client['firstName']}",
        start=f"{date.today().year}-01-01",
        end=None,
        amount=90_000.0,
        type="Living",
        isGoal=False,
    )]


def networth_for_client(ds: Datastore, client: dict) -> em.NetWorth:
    assets = sum(a.value for a in assets_for_client(ds, client))
    liabilities = sum(l.balance for l in liabilities_for_client(ds, client))
    return em.NetWorth(
        assets=round(assets, 2),
        liabilities=round(liabilities, 2),
        net=round(assets - liabilities, 2),
    )


def plan_summary(plan: dict) -> em.PlanSummary:
    return em.PlanSummary(
        planId=plan["id"],
        planName=plan["planName"],
        planType=_plan_type(plan["planName"]),  # type: ignore[arg-type]
        probabilityOfSuccess=plan["probabilityOfSuccess"],
        confidenceAge=plan["confidenceAge"],
        lastModified=plan["lastModified"],
    )


def plan_detail(plan: dict) -> em.PlanDetail:
    return em.PlanDetail(
        planId=plan["id"],
        clientId=plan["clientId"],
        planName=plan["planName"],
        planType=_plan_type(plan["planName"]),  # type: ignore[arg-type]
        probabilityOfSuccess=plan["probabilityOfSuccess"],
        confidenceAge=plan["confidenceAge"],
        goals=[
            em.PlanGoalView(
                id=g["id"],
                name=g["name"],
                type=g["type"],
                targetAmount=g["targetAmount"],
                targetDate=g["targetDate"],
                fundedPct=g["fundedPct"],
            )
            for g in plan["goals"]
        ],
        lastModified=plan["lastModified"],
    )
