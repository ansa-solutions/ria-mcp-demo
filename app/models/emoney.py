"""Pydantic response models for the eMoney mock (requirements section 4.4)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _BaseEM(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClientSummary(_BaseEM):
    clientId: str
    externalId: str
    firstName: str
    lastName: str
    dob: date
    maritalStatus: str
    owningAdvisorId: str


class ClientDetail(_BaseEM):
    clientId: str
    externalId: str
    firstName: str
    lastName: str
    dob: date
    maritalStatus: str
    owningAdvisorId: str
    email: str
    phone: str
    employmentStatus: Literal["Employed", "Retired", "Self-Employed"]
    occupation: str | None = None
    createdDate: datetime


class Asset(_BaseEM):
    name: str
    type: Literal["Investment", "Cash", "RealEstate", "Other"]
    value: float
    sourceSystemId: str


class Liability(_BaseEM):
    name: str
    type: str
    balance: float
    interestRate: float


class Income(_BaseEM):
    name: str
    type: Literal["Salary", "PensionSocialSecurity", "Investment", "Other"]
    amount: float
    inflationRate: float


class Expense(_BaseEM):
    name: str
    start: date
    end: date | None = None
    amount: float
    type: str
    isGoal: bool


class NetWorth(_BaseEM):
    assets: float
    liabilities: float
    net: float


class PlanSummary(_BaseEM):
    planId: str
    planName: str
    planType: Literal["BaseFacts", "WhatIf", "AdvancedScenario"]
    probabilityOfSuccess: float
    confidenceAge: int
    lastModified: datetime


class PlanGoalView(_BaseEM):
    id: str
    name: str
    type: Literal["Retirement", "Education", "MajorPurchase", "Legacy"]
    targetAmount: float
    targetDate: date
    fundedPct: float


class PlanDetail(_BaseEM):
    planId: str
    clientId: str
    planName: str
    planType: Literal["BaseFacts", "WhatIf", "AdvancedScenario"]
    probabilityOfSuccess: float
    confidenceAge: int
    goals: list[PlanGoalView]
    lastModified: datetime
