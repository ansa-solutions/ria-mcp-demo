"""Pydantic response models for the Orion mock (requirements section 4.5)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _BaseOrion(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AuthorizationUser(_BaseOrion):
    userId: int
    firmId: int
    isAdvisor: bool
    userName: str


class RepView(_BaseOrion):
    id: int
    name: str


class PortfolioClient(_BaseOrion):
    id: int
    name: str
    firstName: str | None = None
    lastName: str | None = None
    rep: RepView
    address1: str
    city: str
    state: str
    zip: str
    value: float
    isActive: bool
    lastUpdated: datetime


class PortfolioRegistration(_BaseOrion):
    id: int
    clientId: int
    registrationType: str
    name: str
    accountCount: int


class PortfolioAccount(_BaseOrion):
    id: int
    clientId: int
    registrationId: int
    name: str
    custodialAccountNumber: str
    custodian: str
    accountType: str
    value: float
    isActive: bool
    status: Literal["Active", "Closed"]
    feeSchedulePct: float


class PortfolioAsset(_BaseOrion):
    id: int
    accountId: int
    symbol: str
    cusip: str
    description: str
    assetClass: str
    quantity: float
    value: float
    asOfDate: date


class PortfolioTransaction(_BaseOrion):
    id: int
    accountId: int
    tradeDate: datetime
    settlementDate: datetime
    type: str
    symbol: str | None = None
    amount: float
    quantity: float | None = None
    price: float | None = None
    description: str


class CustodianRow(_BaseOrion):
    id: int
    name: str
    code: str


class BillingSchedule(_BaseOrion):
    id: int
    name: str
    feePct: float
    tier: str


class BillingInstance(_BaseOrion):
    id: int
    nickName: str
    statusValue: str
    runForGroup: str
    runForAccounts: str
    billType: str
    isMockBill: bool
    periodStart: date | None
    periodEnd: date | None
    householdCount: int
    marketValue: float
    balanceDue: float
    createdDate: date
    createdBy: str
    hasValidBills: bool
    asOfDate: datetime


class BillingClientListRow(_BaseOrion):
    clientId: int
    clientName: str
    marketValue: float
    fee: float


# Reporting/Scope: request + response
class PerformanceOption(_BaseOrion):
    calculationMethod: Literal["TWR", "IRR", "MWR"]
    annualize: bool | None = None
    calcGrossOfFees: bool | None = None


class DateRange(_BaseOrion):
    quickDate: str | None = None
    start: date | None = None
    end: date | None = None


class ScopeCalculation(_BaseOrion):
    type: Literal[
        "AccountValue", "Performance", "ContributionWithdrawal",
        "NetFlows", "GainLoss",
    ]
    name: str
    performanceOption: PerformanceOption | None = None
    dateRange: DateRange | None = None


class ScopeRequest(_BaseOrion):
    entity: Literal["Household", "Representative", "Registration", "Account", "PortfolioGroup"]
    entityIds: list[int] = Field(default_factory=list)
    asOfDate: date | None = None
    calculations: list[ScopeCalculation]


class ScopeResultRow(_BaseOrion):
    entity: str
    entityId: int
    name: str
    asOfDate: date | None = None
    results: dict[str, Any]
