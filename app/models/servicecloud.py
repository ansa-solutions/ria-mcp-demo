"""Pydantic response models for the Service Cloud mock (Path B simple REST)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _BaseSC(BaseModel):
    model_config = ConfigDict(extra="forbid")


CaseStatus = Literal["New", "In Process", "On Hold", "Closed"]
CasePriority = Literal["High", "Medium", "Low"]
CaseOrigin = Literal["Phone", "Email", "Web"]


class CaseView(_BaseSC):
    id: str
    caseNumber: str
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
    isEscalated: bool


class CaseCommentView(_BaseSC):
    id: str
    caseId: str
    author: str
    createdDate: datetime
    body: str


class CaseStatusBucket(_BaseSC):
    New: int
    InProcess: int
    OnHold: int
    Closed: int


class CasePriorityBucket(_BaseSC):
    High: int
    Medium: int
    Low: int


class CaseOriginBucket(_BaseSC):
    Phone: int
    Email: int
    Web: int


class CaseSummary(_BaseSC):
    byStatus: CaseStatusBucket
    byPriority: CasePriorityBucket
    byOrigin: CaseOriginBucket
    total: int


class CasesAgingBucket(_BaseSC):
    bucket: Literal["0-7d", "7-30d", "30+d"]
    count: int
    avgAgeDays: float
