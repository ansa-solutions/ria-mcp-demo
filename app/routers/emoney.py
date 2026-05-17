"""eMoney mock (requirements section 4.4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import datastore as datastore_module
from ..auth import require_emoney_auth
from ..models import emoney as em
from ..transformers import to_emoney as tx

router = APIRouter(
    prefix="/emoney",
    tags=["emoney"],
    dependencies=[Depends(require_emoney_auth)],
)


def _ds():
    return datastore_module.get()


def _require_client(client_id: str) -> dict:
    ds = _ds()
    c = ds.clients.get(client_id)
    if not c:
        raise HTTPException(status_code=404, detail=f"Client {client_id} not found")
    return c


@router.get("/clients", response_model=list[em.ClientSummary])
async def list_clients() -> list[em.ClientSummary]:
    ds = _ds()
    return [tx.client_summary(c) for c in ds.clients.values() if c["role"] == "Primary"]


@router.get("/clients/{client_id}", response_model=em.ClientDetail)
async def get_client(client_id: str) -> em.ClientDetail:
    return tx.client_detail(_require_client(client_id))


@router.get("/clients/{client_id}/assets", response_model=list[em.Asset])
async def get_client_assets(client_id: str) -> list[em.Asset]:
    client = _require_client(client_id)
    return tx.assets_for_client(_ds(), client)


@router.get("/clients/{client_id}/liabilities", response_model=list[em.Liability])
async def get_client_liabilities(client_id: str) -> list[em.Liability]:
    client = _require_client(client_id)
    return tx.liabilities_for_client(_ds(), client)


@router.get("/clients/{client_id}/incomes", response_model=list[em.Income])
async def get_client_incomes(client_id: str) -> list[em.Income]:
    client = _require_client(client_id)
    return tx.incomes_for_client(_ds(), client)


@router.get("/clients/{client_id}/expenses", response_model=list[em.Expense])
async def get_client_expenses(
    client_id: str,
    isGoal: bool | None = Query(default=None),
) -> list[em.Expense]:
    client = _require_client(client_id)
    if isGoal is True:
        return tx.goal_expenses_for_client(_ds(), client)
    if isGoal is False:
        return tx.non_goal_expenses_for_client(_ds(), client)
    return (
        tx.non_goal_expenses_for_client(_ds(), client)
        + tx.goal_expenses_for_client(_ds(), client)
    )


@router.get("/clients/{client_id}/networth", response_model=em.NetWorth)
async def get_client_networth(client_id: str) -> em.NetWorth:
    client = _require_client(client_id)
    return tx.networth_for_client(_ds(), client)


@router.get("/clients/{client_id}/plans", response_model=list[em.PlanSummary])
async def list_client_plans(client_id: str) -> list[em.PlanSummary]:
    ds = _ds()
    _require_client(client_id)
    plan_ids = ds.plans_by_client.get(client_id, [])
    return [tx.plan_summary(ds.plans[p]) for p in plan_ids]


@router.get("/clients/{client_id}/plans/{plan_id}", response_model=em.PlanDetail)
async def get_client_plan(client_id: str, plan_id: str) -> em.PlanDetail:
    ds = _ds()
    _require_client(client_id)
    plan = ds.plans.get(plan_id)
    if not plan or plan["clientId"] != client_id:
        raise HTTPException(status_code=404,
                            detail=f"Plan {plan_id} not found for client {client_id}")
    return tx.plan_detail(plan)
