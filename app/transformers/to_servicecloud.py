"""Pure functions: canonical Case / CaseComment dicts → Service Cloud shapes."""

from __future__ import annotations

from ..datastore import Datastore
from ..models import servicecloud as sc


def case_view(case: dict) -> sc.CaseView:
    return sc.CaseView(
        id=case["id"],
        caseNumber=case["caseNumber"],
        householdId=case["householdId"],
        primaryClientId=case["primaryClientId"],
        subject=case["subject"],
        description=case["description"],
        status=case["status"],
        priority=case["priority"],
        origin=case["origin"],
        type=case["type"],
        reason=case["reason"],
        createdDate=case["createdDate"],
        closedDate=case.get("closedDate"),
        lastModifiedDate=case["lastModifiedDate"],
        ownerAdvisorId=case["ownerAdvisorId"],
        isEscalated=case["isEscalated"],
    )


def case_comment_view(comment: dict) -> sc.CaseCommentView:
    return sc.CaseCommentView(
        id=comment["id"],
        caseId=comment["caseId"],
        author=comment["author"],
        createdDate=comment["createdDate"],
        body=comment["body"],
    )


def case_summary(ds: Datastore) -> sc.CaseSummary:
    raw = ds.analytics_cache.get("servicecloud:case-summary", {})
    by_status = raw.get("byStatus", {})
    by_priority = raw.get("byPriority", {})
    by_origin = raw.get("byOrigin", {})
    return sc.CaseSummary(
        byStatus=sc.CaseStatusBucket(
            New=by_status.get("New", 0),
            InProcess=by_status.get("In Process", 0),
            OnHold=by_status.get("On Hold", 0),
            Closed=by_status.get("Closed", 0),
        ),
        byPriority=sc.CasePriorityBucket(
            High=by_priority.get("High", 0),
            Medium=by_priority.get("Medium", 0),
            Low=by_priority.get("Low", 0),
        ),
        byOrigin=sc.CaseOriginBucket(
            Phone=by_origin.get("Phone", 0),
            Email=by_origin.get("Email", 0),
            Web=by_origin.get("Web", 0),
        ),
        total=raw.get("total", 0),
    )


def cases_aging(ds: Datastore) -> list[sc.CasesAgingBucket]:
    raw = ds.analytics_cache.get("servicecloud:cases-aging", [])
    return [sc.CasesAgingBucket(**r) for r in raw]
