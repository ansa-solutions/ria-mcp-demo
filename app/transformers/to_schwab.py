"""Pure functions: canonical Account/Holding/Transaction → Schwab Trader API shapes.

Applies the Smith Family balance discrepancy (``acct-smith-ira``):
Schwab reports the canonical balance as-is. The Orion transformer subtracts
``SMITH_DISCREPANCY_ORION_MINUS`` for the same account to produce the seeded
mismatch.
"""

from __future__ import annotations

import hashlib
from typing import Any

from ..datastore import Datastore
from ..models import schwab as sw
from ..services.pricing import SYMBOL_UNIVERSE


_ACCOUNT_TYPE_MAP: dict[str, str] = {
    "IRA": "IRA",
    "Roth IRA": "ROTH_IRA",
    "Joint": "CASH",
    "Individual": "CASH",
    "Trust": "TRUST",
    "401k": "401K",
}

_ASSET_TYPE_MAP: dict[str, str] = {
    "Equity": "EQUITY",
    "FixedIncome": "FIXED_INCOME",
    "Cash": "CASH_EQUIVALENT",
    "Alternative": "ALTERNATIVE",
}


def _activity_id(txn_id: str) -> int:
    h = hashlib.sha256(txn_id.encode()).hexdigest()
    return int(h[:10], 16)  # ~12-digit positive int


def _sub_account_for(txn: dict) -> str:
    if txn["type"] == "DIVIDEND_OR_INTEREST":
        return "DIV"
    return "CASH"


def _latest_balance(ds: Datastore, account_id: str) -> float:
    daily = ds.daily_balances.get(account_id, {})
    if not daily:
        return 0.0
    return float(daily[max(daily.keys())]["marketValue"])


def _cash_balance(ds: Datastore, account_id: str) -> float:
    daily = ds.daily_balances.get(account_id, {})
    if not daily:
        return 0.0
    return float(daily[max(daily.keys())]["cashBalance"])


def account_number_mapping(account: dict) -> sw.AccountNumberMapping:
    return sw.AccountNumberMapping(
        accountNumber=account["custodialAccountNumber"],
        hashValue=account["schwabAccountHash"],
    )


def _instrument_for(holding: dict) -> sw.Instrument:
    return sw.Instrument(
        assetType=_ASSET_TYPE_MAP.get(holding["assetClass"], "EQUITY"),
        cusip=holding["cusip"],
        symbol=holding["symbol"],
        description=holding["description"],
    )


def _position_for(holding: dict, current_price: float) -> sw.Position:
    qty = holding["quantity"]
    avg_cost = holding["averageCost"]
    market_value = qty * current_price
    long_open_pl = market_value - qty * avg_cost
    return sw.Position(
        shortQuantity=0.0,
        averagePrice=avg_cost,
        currentDayProfitLoss=0.0,
        currentDayProfitLossPercentage=0.0,
        longQuantity=qty,
        settledLongQuantity=qty,
        instrument=_instrument_for(holding),
        marketValue=round(market_value, 2),
        averageLongPrice=avg_cost,
        longOpenProfitLoss=round(long_open_pl, 2),
    )


def securities_account(
    ds: Datastore,
    account: dict,
    include_positions: bool,
) -> sw.SecuritiesAccount:
    """Build a SecuritiesAccount block. Smith IRA gets the canonical balance
    (Orion will under-report by SMITH_DISCREPANCY_ORION_MINUS)."""
    cash = _cash_balance(ds, account["id"])
    liquidation = _latest_balance(ds, account["id"])
    long_mv = max(0.0, liquidation - cash)

    positions: list[sw.Position] | None = None
    if include_positions:
        holdings_in_acct = [h for h in ds.holdings.values() if h["accountId"] == account["id"]]
        # Use the universe's current price for each holding (mirror of pricing.SYMBOL_UNIVERSE)
        prices = {s.symbol: s.price for s in SYMBOL_UNIVERSE}
        positions = [
            _position_for(h, prices.get(h["symbol"], h["averageCost"]))
            for h in holdings_in_acct
        ]

    initial = sw.InitialBalances(
        cashBalance=round(cash, 2),
        buyingPower=round(cash * 2.0, 2),
        equity=round(liquidation, 2),
        liquidationValue=round(liquidation, 2),
        longMarketValue=round(long_mv, 2),
    )
    current = sw.CurrentBalances(
        cashBalance=round(cash, 2),
        liquidationValue=round(liquidation, 2),
        longMarketValue=round(long_mv, 2),
        buyingPower=round(cash * 2.0, 2),
    )
    projected = sw.ProjectedBalances(cashAvailableForTrading=round(cash, 2))
    return sw.SecuritiesAccount(
        type=_ACCOUNT_TYPE_MAP.get(account["accountType"], "CASH"),  # type: ignore[arg-type]
        accountNumber=account["custodialAccountNumber"],
        positions=positions,
        initialBalances=initial,
        currentBalances=current,
        projectedBalances=projected,
    )


def account_response(ds: Datastore, account: dict, include_positions: bool) -> sw.AccountResponse:
    return sw.AccountResponse(
        securitiesAccount=securities_account(ds, account, include_positions),
    )


def transaction_response(txn: dict, account_number: str) -> sw.TransactionResponse:
    transfer_items: list[sw.TransferItem] = []
    if txn.get("symbol"):
        transfer_items.append(sw.TransferItem(
            instrument=sw.TransferItemInstrument(
                symbol=txn["symbol"],
                assetType="EQUITY",
            ),
            amount=txn.get("quantity"),
            cost=txn["netAmount"] if txn["type"] == "TRADE" else None,
            price=txn.get("price"),
        ))

    return sw.TransactionResponse(
        activityId=_activity_id(txn["id"]),
        time=txn["tradeDate"],
        description=txn["description"],
        accountNumber=account_number,
        type=txn["type"],
        status="VALID",
        subAccount=_sub_account_for(txn),  # type: ignore[arg-type]
        tradeDate=txn["tradeDate"],
        settlementDate=txn["settlementDate"],
        positionId=None,
        orderId=None,
        netAmount=txn["netAmount"],
        activityType="EXECUTION" if txn["type"] == "TRADE" else "DIVIDEND",
        transferItems=transfer_items,
    )
