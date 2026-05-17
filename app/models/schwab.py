"""Pydantic response models for the Schwab Trader API mock.

Shapes derived from the API reference doc (which mirrors the community OpenAPI
at github.com/Patch-Code-Prosperity/Schwab-API-Sandbox). Production migration
to real Schwab Advisor Center / OpenView Gateway is a base-URL + auth swap.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _BaseSchwab(BaseModel):
    model_config = ConfigDict(extra="forbid")


SchwabAccountType = Literal["CASH", "MARGIN", "IRA", "ROTH_IRA", "TRUST", "401K"]

TransactionTypeEnum = Literal[
    "TRADE", "RECEIVE_AND_DELIVER", "DIVIDEND_OR_INTEREST",
    "ACH_RECEIPT", "ACH_DISBURSEMENT", "CASH_RECEIPT", "CASH_DISBURSEMENT",
    "ELECTRONIC_FUND", "WIRE_OUT", "WIRE_IN", "JOURNAL", "MEMORANDUM",
    "MARGIN_CALL", "MONEY_MARKET", "SMA_ADJUSTMENT",
]


class AccountNumberMapping(_BaseSchwab):
    accountNumber: str
    hashValue: str


class Instrument(_BaseSchwab):
    assetType: Literal["EQUITY", "FIXED_INCOME", "CASH_EQUIVALENT", "MUTUAL_FUND",
                       "INDEX", "ETF", "OPTION", "FUTURE", "FOREX", "ALTERNATIVE"]
    cusip: str
    symbol: str
    description: str


class Position(_BaseSchwab):
    shortQuantity: float = 0.0
    averagePrice: float
    currentDayProfitLoss: float = 0.0
    currentDayProfitLossPercentage: float = 0.0
    longQuantity: float
    settledLongQuantity: float
    instrument: Instrument
    marketValue: float
    averageLongPrice: float
    longOpenProfitLoss: float = 0.0


class InitialBalances(_BaseSchwab):
    cashBalance: float
    buyingPower: float
    equity: float
    liquidationValue: float
    longMarketValue: float


class CurrentBalances(_BaseSchwab):
    cashBalance: float
    liquidationValue: float
    longMarketValue: float
    buyingPower: float


class ProjectedBalances(_BaseSchwab):
    cashAvailableForTrading: float


class SecuritiesAccount(_BaseSchwab):
    type: SchwabAccountType
    accountNumber: str
    roundTrips: int = 0
    isDayTrader: bool = False
    isClosingOnlyRestricted: bool = False
    pfcbFlag: bool = False
    positions: list[Position] | None = None
    initialBalances: InitialBalances
    currentBalances: CurrentBalances
    projectedBalances: ProjectedBalances


class AccountResponse(_BaseSchwab):
    securitiesAccount: SecuritiesAccount


class TransferItemInstrument(_BaseSchwab):
    symbol: str | None = None
    assetType: str | None = None


class TransferItem(_BaseSchwab):
    instrument: TransferItemInstrument
    amount: float | None = None
    cost: float | None = None
    price: float | None = None


class TransactionResponse(_BaseSchwab):
    activityId: int
    time: datetime
    description: str
    accountNumber: str
    type: TransactionTypeEnum
    status: Literal["VALID", "INVALID", "PENDING"]
    subAccount: Literal["CASH", "MARGIN", "SHORT", "DIV"]
    tradeDate: datetime
    settlementDate: datetime
    positionId: int | None = None
    orderId: int | None = None
    netAmount: float
    activityType: str
    transferItems: list[TransferItem] = []
