"""Salesforce Service Cloud mock — Path B simple REST (requirements section 4.2)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import datastore as datastore_module
from ..auth import require_read_token
from ..models import servicecloud as sc
from ..transformers import to_servicecloud as tx

router = APIRouter(
    prefix="/servicecloud/v1",
    tags=["servicecloud"],
    dependencies=[Depends(require_read_token)],
)


def _ds():
    return datastore_module.get()


@router.get("/cases", response_model=list[sc.CaseView])
async def list_cases(
    householdId: str | None = None,
    status: Literal["open", "closed", "all"] = "open",
    priority: Literal["High", "Medium", "Low"] | None = None,
    advisorId: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[sc.CaseView]:
    ds = _ds()
    rows = list(ds.cases.values())
    if householdId:
        rows = [r for r in rows if r["householdId"] == householdId]
    if status == "open":
        rows = [r for r in rows if r["status"] != "Closed"]
    elif status == "closed":
        rows = [r for r in rows if r["status"] == "Closed"]
    if priority:
        rows = [r for r in rows if r["priority"] == priority]
    if advisorId:
        rows = [r for r in rows if r["ownerAdvisorId"] == advisorId]
    rows.sort(key=lambda r: r["createdDate"], reverse=True)
    rows = rows[:limit]
    return [tx.case_view(r) for r in rows]


@router.get("/cases/{case_id}", response_model=sc.CaseView)
async def get_case(case_id: str) -> sc.CaseView:
    ds = _ds()
    c = ds.cases.get(case_id)
    if not c:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    return tx.case_view(c)


@router.get("/cases/{case_id}/comments", response_model=list[sc.CaseCommentView])
async def list_case_comments(case_id: str) -> list[sc.CaseCommentView]:
    ds = _ds()
    if case_id not in ds.cases:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    comments = ds.case_comments.get(case_id, [])
    comments_sorted = sorted(comments, key=lambda c: c["createdDate"])
    return [tx.case_comment_view(c) for c in comments_sorted]


@router.get("/households/{household_id}/cases", response_model=list[sc.CaseView])
async def list_household_cases(household_id: str) -> list[sc.CaseView]:
    """Convenience: equivalent to /cases?householdId={id}&status=all."""
    ds = _ds()
    if household_id not in ds.households:
        raise HTTPException(status_code=404, detail=f"Household {household_id} not found")
    case_ids = ds.cases_by_household.get(household_id, [])
    rows = [ds.cases[cid] for cid in case_ids]
    rows.sort(key=lambda r: r["createdDate"], reverse=True)
    return [tx.case_view(r) for r in rows]


@router.get("/analytics/case-summary", response_model=sc.CaseSummary)
async def analytics_case_summary() -> sc.CaseSummary:
    return tx.case_summary(_ds())


@router.get("/analytics/cases-aging", response_model=list[sc.CasesAgingBucket])
async def analytics_cases_aging() -> list[sc.CasesAgingBucket]:
    return tx.cases_aging(_ds())
