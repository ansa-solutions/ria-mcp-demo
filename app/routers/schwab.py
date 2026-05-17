"""Schwab Trader API mock (requirements section 4.3).

Paths match the real Schwab Trader API so production migration is a base-URL
swap (modulo the OAuth handshake, which isn't mocked here).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import datastore as datastore_module
from ..auth import require_read_token
from ..models import schwab as sw
from ..transformers import to_schwab as tx

router = APIRouter(
    prefix="/schwab/trader/v1",
    tags=["schwab"],
    dependencies=[Depends(require_read_token)],
)


def _ds():
    return datastore_module.get()


def _resolve_account_by_hash(account_hash: str) -> dict:
    ds = _ds()
    for acct in ds.accounts.values():
        if acct.get("schwabAccountHash") == account_hash:
            return acct
    raise HTTPException(status_code=404, detail=f"Account hash {account_hash} not found")


@router.get("/accounts/accountNumbers", response_model=list[sw.AccountNumberMapping])
async def list_account_numbers() -> list[sw.AccountNumberMapping]:
    ds = _ds()
    return [tx.account_number_mapping(a) for a in ds.accounts.values()]


@router.get("/accounts", response_model=list[sw.AccountResponse])
async def list_accounts(
    fields: str | None = Query(default=None, description='Set to "positions" to include holdings.'),
) -> list[sw.AccountResponse]:
    ds = _ds()
    include_positions = (fields or "").lower() == "positions"
    return [
        tx.account_response(ds, acct, include_positions)
        for acct in ds.accounts.values()
    ]


@router.get("/accounts/{account_hash}", response_model=sw.AccountResponse)
async def get_account(
    account_hash: str,
    fields: str | None = Query(default=None),
) -> sw.AccountResponse:
    acct = _resolve_account_by_hash(account_hash)
    include_positions = (fields or "").lower() == "positions"
    return tx.account_response(_ds(), acct, include_positions)


@router.get(
    "/accounts/{account_hash}/transactions",
    response_model=list[sw.TransactionResponse],
)
async def get_account_transactions(
    account_hash: str,
    startDate: datetime = Query(..., description="ISO 8601 start (inclusive)."),
    endDate: datetime = Query(..., description="ISO 8601 end (inclusive)."),
    types: str = Query(..., description="One or more comma-separated Schwab TransactionType values."),
) -> list[sw.TransactionResponse]:
    # Normalize naive datetimes to UTC so comparisons against aware tradeDates work.
    if startDate.tzinfo is None:
        startDate = startDate.replace(tzinfo=timezone.utc)
    if endDate.tzinfo is None:
        endDate = endDate.replace(tzinfo=timezone.utc)
    if startDate > endDate:
        raise HTTPException(status_code=400, detail="startDate must be <= endDate")
    type_set = {t.strip() for t in types.split(",") if t.strip()}
    if not type_set:
        raise HTTPException(status_code=400, detail="types must include at least one TransactionType")

    ds = _ds()
    acct = _resolve_account_by_hash(account_hash)
    account_number = acct["custodialAccountNumber"]
    out: list[sw.TransactionResponse] = []
    for txn_id in ds.transactions_by_account.get(acct["id"], []):
        txn = ds.transactions[txn_id]
        if txn["type"] not in type_set:
            continue
        trade_dt = datetime.fromisoformat(txn["tradeDate"].replace("Z", "+00:00"))
        if not (startDate <= trade_dt <= endDate):
            continue
        out.append(tx.transaction_response(txn, account_number))
    out.sort(key=lambda t: t.tradeDate, reverse=True)
    return out
