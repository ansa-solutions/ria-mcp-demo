"""Pydantic response models for the Salesforce FSC mock (Path B simple REST)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _BaseSF(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddressView(_BaseSF):
    street: str
    city: str
    state: str
    zip: str


class HouseholdSummary(_BaseSF):
    id: str
    name: str
    tier: Literal["Platinum", "Gold", "Silver", "Bronze"]
    primaryAdvisorId: str
    primaryAdvisorName: str
    totalAUM: float
    lastContactDate: date
    isHero: bool


class HouseholdDetail(_BaseSF):
    id: str
    name: str
    tier: Literal["Platinum", "Gold", "Silver", "Bronze"]
    primaryAdvisorId: str
    primaryAdvisorName: str
    totalAUM: float
    address: AddressView
    phone: str
    email: str
    notes: str | None = None
    memberCount: int
    lastContactDate: date
    createdDate: date
    isHero: bool


class ClientView(_BaseSF):
    id: str
    householdId: str
    firstName: str
    lastName: str
    dob: date
    email: str
    phone: str
    ssn: str
    role: Literal["Primary", "Spouse", "Dependent"]
    maritalStatus: str
    employmentStatus: Literal["Employed", "Retired", "Self-Employed"]
    occupation: str | None = None


class FinancialAccountView(_BaseSF):
    id: str
    custodialAccountNumber: str
    custodian: Literal["Schwab", "Pershing"]
    accountType: str
    primaryOwnerName: str
    currentValue: float
    status: Literal["Active", "Closed"]


class GoalView(_BaseSF):
    id: str
    householdId: str
    primaryClientId: str
    name: str
    type: Literal["Retirement", "Education", "MajorPurchase", "Legacy"]
    targetAmount: float
    targetDate: date
    currentFunding: float
    fundedPct: float


class AdvisorView(_BaseSF):
    id: str
    name: str
    email: str
    officeId: str


class AdvisorHouseholdSummary(_BaseSF):
    id: str
    name: str
    tier: Literal["Platinum", "Gold", "Silver", "Bronze"]
    totalAUM: float


class AumByTierRow(_BaseSF):
    tier: Literal["Platinum", "Gold", "Silver", "Bronze"]
    householdCount: int
    totalAUM: float
    avgAUM: float


class AumByAdvisorRow(_BaseSF):
    advisorId: str
    advisorName: str
    householdCount: int
    totalAUM: float
    avgAUM: float


class AumByAdvisorAndTierRow(_BaseSF):
    advisorId: str
    advisorName: str
    tier: Literal["Platinum", "Gold", "Silver", "Bronze"]
    householdCount: int
    totalAUM: float
