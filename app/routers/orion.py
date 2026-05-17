"""Orion Advisor Solutions mock (requirements section 4.5)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from .. import datastore as datastore_module
from ..auth import require_orion_session
from ..models import orion as oo
from ..transformers import to_orion as tx

router = APIRouter(
    prefix="/orion/api/v1",
    tags=["orion"],
    dependencies=[Depends(require_orion_session)],
)


def _ds():
    return datastore_module.get()


# ---------------------------- Authorization ----------------------------

@router.get("/Authorization/User", response_model=oo.AuthorizationUser)
async def authorization_user() -> oo.AuthorizationUser:
    return oo.AuthorizationUser(
        userId=10042,
        firmId=2001,
        isAdvisor=True,
        userName="connectai.demo",
    )


# ---------------------------- Portfolio ----------------------------

@router.get("/Portfolio/Clients", response_model=list[oo.PortfolioClient])
async def list_portfolio_clients(
    hasValue: bool = Query(default=True),
    select: str | None = Query(default=None, alias="$select"),
    top: int | None = Query(default=None, alias="$top"),
    skip: int | None = Query(default=None, alias="$skip"),
) -> list[oo.PortfolioClient]:
    ds = _ds()
    rows = [tx.portfolio_client(ds, hh) for hh in ds.households.values()]
    if hasValue:
        rows = [r for r in rows if r.value > 0]
    if skip:
        rows = rows[skip:]
    if top:
        rows = rows[:top]
    return rows


@router.get("/Portfolio/Clients/{client_id}", response_model=oo.PortfolioClient)
async def get_portfolio_client(client_id: int) -> oo.PortfolioClient:
    ds = _ds()
    canonical = tx.household_from_int(ds, client_id)
    if not canonical or canonical not in ds.households:
        raise HTTPException(status_code=404, detail=f"Client {client_id} not found")
    return tx.portfolio_client(ds, ds.households[canonical])


@router.get("/Portfolio/Registrations", response_model=list[oo.PortfolioRegistration])
async def list_registrations(
    clientId: int | None = Query(default=None),
) -> list[oo.PortfolioRegistration]:
    ds = _ds()
    rows = [tx.portfolio_registration(ds, hh) for hh in ds.households.values()]
    if clientId is not None:
        rows = [r for r in rows if r.clientId == clientId]
    return rows


@router.get("/Portfolio/Accounts", response_model=list[oo.PortfolioAccount])
async def list_portfolio_accounts(
    hasValue: bool = Query(default=True),
    clientId: int | None = Query(default=None),
) -> list[oo.PortfolioAccount]:
    ds = _ds()
    rows = [tx.portfolio_account(ds, a) for a in ds.accounts.values()]
    if hasValue:
        rows = [r for r in rows if r.value > 0]
    if clientId is not None:
        rows = [r for r in rows if r.clientId == clientId]
    return rows


@router.get("/Portfolio/Accounts/{account_id}", response_model=oo.PortfolioAccount)
async def get_portfolio_account(account_id: int) -> oo.PortfolioAccount:
    ds = _ds()
    canonical = tx.account_from_int(ds, account_id)
    if not canonical or canonical not in ds.accounts:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
    return tx.portfolio_account(ds, ds.accounts[canonical])


@router.get("/Portfolio/Assets", response_model=list[oo.PortfolioAsset])
async def list_portfolio_assets(
    hasValue: bool = Query(default=True),
    accountId: int | None = Query(default=None),
) -> list[oo.PortfolioAsset]:
    ds = _ds()
    rows = [tx.portfolio_asset(ds, h) for h in ds.holdings.values()]
    if hasValue:
        rows = [r for r in rows if r.value > 0]
    if accountId is not None:
        rows = [r for r in rows if r.accountId == accountId]
    return rows


@router.get("/Portfolio/Transactions", response_model=list[oo.PortfolioTransaction])
async def list_portfolio_transactions(
    startDate: date | None = Query(default=None),
    accountId: int | None = Query(default=None),
) -> list[oo.PortfolioTransaction]:
    ds = _ds()
    rows: list[oo.PortfolioTransaction] = []
    for txn in ds.transactions.values():
        trade_iso = txn["tradeDate"][:10]
        if startDate and trade_iso < startDate.isoformat():
            continue
        candidate = tx.portfolio_transaction(ds, txn)
        if accountId is not None and candidate.accountId != accountId:
            continue
        rows.append(candidate)
    rows.sort(key=lambda r: r.tradeDate, reverse=True)
    return rows


@router.get("/Portfolio/Custodians/Simple", response_model=list[oo.CustodianRow])
async def list_custodians() -> list[oo.CustodianRow]:
    return tx.custodians_simple()


@router.get("/Portfolio/Representatives", response_model=list[oo.RepView])
async def list_representatives() -> list[oo.RepView]:
    return tx.representatives(_ds())


# ---------------------------- Reporting/Scope ----------------------------

@router.post("/Reporting/Scope", response_model=list[oo.ScopeResultRow])
async def reporting_scope(req: oo.ScopeRequest = Body(...)) -> list[oo.ScopeResultRow]:
    ds = _ds()
    as_of = req.asOfDate or date.today()

    if req.entity != "Household":
        raise HTTPException(
            status_code=400,
            detail=f"Mock only supports entity='Household' (got {req.entity!r})",
        )

    target_ids = req.entityIds or [
        tx.household_int_id(ds, hh_id) for hh_id in ds.households
    ]
    out: list[oo.ScopeResultRow] = []
    for orion_id in target_ids:
        canonical = tx.household_from_int(ds, orion_id)
        if not canonical:
            continue
        hh = ds.households[canonical]
        results: dict[str, Any] = {}
        for calc in req.calculations:
            key = _cache_key(canonical, calc, as_of)
            cached = ds.reporting_cache.get(key)
            if cached is not None:
                results[calc.name] = cached["value"]
            else:
                results[calc.name] = _compute_live(ds, canonical, calc, as_of)
        out.append(oo.ScopeResultRow(
            entity="Household",
            entityId=orion_id,
            name=hh["name"],
            asOfDate=as_of,
            results=results,
        ))
    return out


def _cache_key(canonical_id: str, calc: oo.ScopeCalculation, as_of: date) -> str:
    if calc.type == "AccountValue":
        return f"household:{canonical_id}:AccountValue:asof:{as_of.isoformat()}"
    if calc.type == "Performance":
        dr = calc.dateRange.quickDate if calc.dateRange else None
        if dr == "TrailingOneYear":
            return f"household:{canonical_id}:Performance:TWR:trailingOneYear:{as_of.isoformat()}"
    if calc.type in ("ContributionWithdrawal", "NetFlows"):
        dr = calc.dateRange.quickDate if calc.dateRange else None
        if dr == "QuarterToDate":
            return f"household:{canonical_id}:ContributionWithdrawal:QTD:{as_of.isoformat()}"
    return ""


def _compute_live(ds, canonical_id: str, calc: oo.ScopeCalculation, as_of: date):
    """Live fallback when the cache misses."""
    from ..services import reporting_cache

    today = date.today()
    if calc.type == "AccountValue":
        return reporting_cache._account_value_for_household(ds, canonical_id, as_of, today)
    if calc.type == "Performance":
        start = (
            calc.dateRange.start if calc.dateRange and calc.dateRange.start
            else as_of.replace(year=as_of.year - 1)
        )
        return reporting_cache._twr(ds, canonical_id, start, as_of, today)
    if calc.type in ("ContributionWithdrawal", "NetFlows"):
        start = (
            calc.dateRange.start if calc.dateRange and calc.dateRange.start
            else date(as_of.year, 1, 1)
        )
        return reporting_cache._net_flows(ds, canonical_id, start, as_of)
    return 0.0


# ---------------------------- Billing ----------------------------

@router.get("/Billing/Schedules", response_model=list[oo.BillingSchedule])
async def list_billing_schedules() -> list[oo.BillingSchedule]:
    return tx.billing_schedules()


@router.get("/Billing/Instances", response_model=list[oo.BillingInstance])
async def list_billing_instances() -> list[oo.BillingInstance]:
    return tx.billing_instances(_ds(), date.today())


@router.get("/Billing/Instances/{instance_id}", response_model=oo.BillingInstance)
async def get_billing_instance(instance_id: int) -> oo.BillingInstance:
    matches = [i for i in tx.billing_instances(_ds(), date.today()) if i.id == instance_id]
    if not matches:
        raise HTTPException(status_code=404, detail=f"Billing instance {instance_id} not found")
    return matches[0]


@router.get(
    "/Billing/BillGenerator/Instance/{instance_id}/ClientList",
    response_model=list[oo.BillingClientListRow],
)
async def billing_client_list(instance_id: int) -> list[oo.BillingClientListRow]:
    instances = tx.billing_instances(_ds(), date.today())
    if not any(i.id == instance_id for i in instances):
        raise HTTPException(status_code=404, detail=f"Billing instance {instance_id} not found")
    return tx.billing_client_list(_ds())
