"""Canonical Pydantic v2 models (single source of truth for the synthetic world).

Field names match the JSON wire format from ``ConnectAI_Requirements.md`` section 3
literally (camelCase, including the ``totalAUM`` casing). Vendor-specific shapes
live in sibling modules (``salesforce.py``, ``schwab.py``, ...) and are built by
the ``app.transformers`` package.

Models forbid unknown fields (``extra="forbid"``) so that drift between the
generator and the schema is loud rather than silent.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _CanonicalBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


Tier = Literal["Platinum", "Gold", "Silver", "Bronze"]
ClientRole = Literal["Primary", "Spouse", "Dependent"]
EmploymentStatus = Literal["Employed", "Retired", "Self-Employed"]
Custodian = Literal["Schwab", "Pershing"]
AccountType = Literal["IRA", "Roth IRA", "Joint", "Individual", "Trust", "401k"]
AccountStatus = Literal["Active", "Closed"]
AssetClass = Literal["Equity", "FixedIncome", "Cash", "Alternative"]
CaseStatus = Literal["New", "In Process", "On Hold", "Closed"]
CasePriority = Literal["High", "Medium", "Low"]
CaseOrigin = Literal["Phone", "Email", "Web"]
GoalType = Literal["Retirement", "Education", "MajorPurchase", "Legacy"]

# Schwab TransactionType enum — exact set from API reference section 3.
TransactionType = Literal[
    "TRADE",
    "RECEIVE_AND_DELIVER",
    "DIVIDEND_OR_INTEREST",
    "ACH_RECEIPT",
    "ACH_DISBURSEMENT",
    "CASH_RECEIPT",
    "CASH_DISBURSEMENT",
    "ELECTRONIC_FUND",
    "WIRE_OUT",
    "WIRE_IN",
    "JOURNAL",
    "MEMORANDUM",
    "MARGIN_CALL",
    "MONEY_MARKET",
    "SMA_ADJUSTMENT",
]


class Address(_CanonicalBase):
    street: str
    city: str
    state: str
    zip: str


class Household(_CanonicalBase):
    id: str
    name: str
    tier: Tier
    primaryAdvisorId: str
    address: Address
    phone: str
    email: str
    isHero: bool
    narrative: str | None = None
    notes: str | None = None
    lastContactDate: date
    createdDate: date
    totalAUM: float = 0.0


class Client(_CanonicalBase):
    id: str
    householdId: str
    firstName: str
    lastName: str
    dob: date
    email: str
    phone: str
    ssn: str  # always pre-masked: "***-**-1234"
    role: ClientRole
    maritalStatus: str
    employmentStatus: EmploymentStatus
    occupation: str | None = None


class Advisor(_CanonicalBase):
    id: str
    name: str
    email: str
    officeId: str


class Account(_CanonicalBase):
    id: str
    householdId: str
    primaryOwnerId: str
    secondaryOwnerIds: list[str] = []
    beneficiaryIds: list[str] = []
    custodian: Custodian
    custodialAccountNumber: str
    schwabAccountHash: str
    accountType: AccountType
    feeSchedulePct: float
    openDate: date
    status: AccountStatus


class Holding(_CanonicalBase):
    id: str
    accountId: str
    symbol: str
    cusip: str
    description: str
    assetClass: AssetClass
    quantity: float
    averageCost: float
    asOfDate: date


class DailyBalance(_CanonicalBase):
    accountId: str
    date: date
    marketValue: float
    cashBalance: float
    netFlows: float


class Transaction(_CanonicalBase):
    id: str
    accountId: str
    tradeDate: datetime
    settlementDate: datetime
    type: TransactionType
    symbol: str | None = None
    netAmount: float
    quantity: float | None = None
    price: float | None = None
    description: str


class PlanGoal(_CanonicalBase):
    id: str
    name: str
    type: GoalType
    targetAmount: float
    targetDate: date
    fundedPct: float


class Plan(_CanonicalBase):
    id: str
    clientId: str
    planName: str
    probabilityOfSuccess: float  # 0.0 - 1.0
    confidenceAge: int
    goals: list[PlanGoal] = []
    lastModified: datetime


class Case(_CanonicalBase):
    id: str
    caseNumber: str  # "00001234"
    householdId: str
    primaryClientId: str
    subject: str
    description: str
    status: CaseStatus
    priority: CasePriority
    origin: CaseOrigin
    type: str
    reason: str
    createdDate: datetime
    closedDate: datetime | None = None
    lastModifiedDate: datetime
    ownerAdvisorId: str
    isEscalated: bool = False


class CaseComment(_CanonicalBase):
    id: str
    caseId: str
    author: str
    createdDate: datetime
    body: str


class Goal(_CanonicalBase):
    id: str
    householdId: str
    primaryClientId: str
    name: str
    type: GoalType
    targetAmount: float
    targetDate: date
    currentFunding: float
    fundedPct: float


class Discrepancy(_CanonicalBase):
    id: str
    kind: str
    affectedHouseholdId: str
    description: str
    systemsInvolved: list[str]


__all__ = [
    "Address",
    "Household",
    "Client",
    "Advisor",
    "Account",
    "Holding",
    "DailyBalance",
    "Transaction",
    "Plan",
    "PlanGoal",
    "Case",
    "CaseComment",
    "Goal",
    "Discrepancy",
    "Tier",
    "ClientRole",
    "EmploymentStatus",
    "Custodian",
    "AccountType",
    "AccountStatus",
    "AssetClass",
    "CaseStatus",
    "CasePriority",
    "CaseOrigin",
    "GoalType",
    "TransactionType",
]
