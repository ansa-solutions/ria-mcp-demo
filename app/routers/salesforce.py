"""Salesforce FSC mock — Path B simple REST endpoints (requirements section 4.1)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import datastore as datastore_module
from ..auth import require_read_token
from ..models import salesforce as sf
from ..transformers import to_salesforce as tx

router = APIRouter(
    prefix="/salesforce/v1",
    tags=["salesforce"],
    dependencies=[Depends(require_read_token)],
)


def _ds():
    return datastore_module.get()


def _latest_balance(ds, account_id: str) -> float:
    daily = ds.daily_balances.get(account_id, {})
    if not daily:
        return 0.0
    return float(daily[max(daily.keys())]["marketValue"])


# ---------------------------- Households ----------------------------

@router.get("/households", response_model=list[sf.HouseholdSummary])
async def list_households(
    tier: Literal["Platinum", "Gold", "Silver", "Bronze"] | None = None,
    advisorId: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    orderBy: Literal["aum_desc", "aum_asc", "name"] = "aum_desc",
) -> list[sf.HouseholdSummary]:
    ds = _ds()
    rows = list(ds.households.values())
    if tier:
        rows = [r for r in rows if r["tier"] == tier]
    if advisorId:
        rows = [r for r in rows if r["primaryAdvisorId"] == advisorId]
    if orderBy == "aum_desc":
        rows.sort(key=lambda h: h["totalAUM"], reverse=True)
    elif orderBy == "aum_asc":
        rows.sort(key=lambda h: h["totalAUM"])
    elif orderBy == "name":
        rows.sort(key=lambda h: h["name"])
    rows = rows[:limit]
    return [tx.household_summary(h, ds.advisors[h["primaryAdvisorId"]]) for h in rows]


@router.get("/households/{household_id}", response_model=sf.HouseholdDetail)
async def get_household(household_id: str) -> sf.HouseholdDetail:
    ds = _ds()
    hh = ds.households.get(household_id)
    if not hh:
        raise HTTPException(status_code=404, detail=f"Household {household_id} not found")
    advisor = ds.advisors[hh["primaryAdvisorId"]]
    member_count = len(ds.clients_by_household.get(household_id, []))
    return tx.household_detail(hh, advisor, member_count)


@router.get("/households/{household_id}/members", response_model=list[sf.ClientView])
async def list_household_members(household_id: str) -> list[sf.ClientView]:
    ds = _ds()
    if household_id not in ds.households:
        raise HTTPException(status_code=404, detail=f"Household {household_id} not found")
    client_ids = ds.clients_by_household.get(household_id, [])
    return [tx.client_view(ds.clients[cid]) for cid in client_ids]


@router.get("/households/{household_id}/goals", response_model=list[sf.GoalView])
async def list_household_goals(household_id: str) -> list[sf.GoalView]:
    ds = _ds()
    if household_id not in ds.households:
        raise HTTPException(status_code=404, detail=f"Household {household_id} not found")
    goal_ids = ds.goals_by_household.get(household_id, [])
    out: list[sf.GoalView] = []
    for gid in goal_ids:
        goal = ds.goals[gid]
        if tx.is_goal_dropped_from_salesforce(goal):
            continue  # seeded discrepancy: Salesforce missing the Chen Legacy goal
        out.append(tx.goal_view(goal))
    return out


@router.get(
    "/households/{household_id}/financial-accounts",
    response_model=list[sf.FinancialAccountView],
)
async def list_household_financial_accounts(
    household_id: str,
) -> list[sf.FinancialAccountView]:
    ds = _ds()
    if household_id not in ds.households:
        raise HTTPException(status_code=404, detail=f"Household {household_id} not found")
    account_ids = ds.accounts_by_household.get(household_id, [])
    out: list[sf.FinancialAccountView] = []
    for aid in account_ids:
        acct = ds.accounts[aid]
        owner = ds.clients[acct["primaryOwnerId"]]
        out.append(tx.financial_account_view(acct, owner, _latest_balance(ds, aid)))
    return out


# ---------------------------- Clients ----------------------------

@router.get("/clients/{client_id}", response_model=sf.ClientView)
async def get_client(client_id: str) -> sf.ClientView:
    ds = _ds()
    c = ds.clients.get(client_id)
    if not c:
        raise HTTPException(status_code=404, detail=f"Client {client_id} not found")
    return tx.client_view(c)


# ---------------------------- Advisors ----------------------------

@router.get("/advisors", response_model=list[sf.AdvisorView])
async def list_advisors() -> list[sf.AdvisorView]:
    ds = _ds()
    return [tx.advisor_view(a) for a in ds.advisors.values()]


@router.get("/advisors/{advisor_id}", response_model=sf.AdvisorView)
async def get_advisor(advisor_id: str) -> sf.AdvisorView:
    ds = _ds()
    a = ds.advisors.get(advisor_id)
    if not a:
        raise HTTPException(status_code=404, detail=f"Advisor {advisor_id} not found")
    return tx.advisor_view(a)


@router.get(
    "/advisors/{advisor_id}/households",
    response_model=list[sf.AdvisorHouseholdSummary],
)
async def list_advisor_households(advisor_id: str) -> list[sf.AdvisorHouseholdSummary]:
    ds = _ds()
    if advisor_id not in ds.advisors:
        raise HTTPException(status_code=404, detail=f"Advisor {advisor_id} not found")
    hh_ids = ds.households_by_advisor.get(advisor_id, [])
    rows = [ds.households[h] for h in hh_ids]
    rows.sort(key=lambda h: h["totalAUM"], reverse=True)
    return [tx.advisor_household_summary(h) for h in rows]


# ---------------------------- Analytics ----------------------------

@router.get("/analytics/aum-by-tier", response_model=list[sf.AumByTierRow])
async def analytics_aum_by_tier() -> list[sf.AumByTierRow]:
    return tx.aum_by_tier(_ds())


@router.get("/analytics/aum-by-advisor", response_model=list[sf.AumByAdvisorRow])
async def analytics_aum_by_advisor() -> list[sf.AumByAdvisorRow]:
    return tx.aum_by_advisor(_ds())


@router.get(
    "/analytics/aum-by-advisor-and-tier",
    response_model=list[sf.AumByAdvisorAndTierRow],
)
async def analytics_aum_by_advisor_and_tier() -> list[sf.AumByAdvisorAndTierRow]:
    return tx.aum_by_advisor_and_tier(_ds())
