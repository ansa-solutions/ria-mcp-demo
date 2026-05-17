"""Precompute Salesforce + Service Cloud analytics endpoint answers.

Endpoints covered:
- ``/salesforce/v1/analytics/aum-by-tier``
- ``/salesforce/v1/analytics/aum-by-advisor``
- ``/salesforce/v1/analytics/aum-by-advisor-and-tier``
- ``/servicecloud/v1/analytics/case-summary``
- ``/servicecloud/v1/analytics/cases-aging``

Cached results are stored under stable keys so router handlers are O(1).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timezone

from ..datastore import Datastore

logger = logging.getLogger(__name__)

TIER_ORDER = ["Platinum", "Gold", "Silver", "Bronze"]


def _by_tier(ds: Datastore) -> list[dict]:
    by_tier: dict[str, list[float]] = defaultdict(list)
    for hh in ds.households.values():
        by_tier[hh["tier"]].append(float(hh.get("totalAUM", 0.0)))
    out: list[dict] = []
    for tier in TIER_ORDER:
        vals = by_tier.get(tier, [])
        total = sum(vals)
        count = len(vals)
        avg = (total / count) if count else 0.0
        out.append({
            "tier": tier,
            "householdCount": count,
            "totalAUM": round(total, 2),
            "avgAUM": round(avg, 2),
        })
    return out


def _by_advisor(ds: Datastore) -> list[dict]:
    by_advisor: dict[str, list[float]] = defaultdict(list)
    for hh in ds.households.values():
        by_advisor[hh["primaryAdvisorId"]].append(float(hh.get("totalAUM", 0.0)))
    out: list[dict] = []
    for advisor_id, advisor in ds.advisors.items():
        vals = by_advisor.get(advisor_id, [])
        total = sum(vals)
        count = len(vals)
        avg = (total / count) if count else 0.0
        out.append({
            "advisorId": advisor_id,
            "advisorName": advisor["name"],
            "householdCount": count,
            "totalAUM": round(total, 2),
            "avgAUM": round(avg, 2),
        })
    out.sort(key=lambda r: r["totalAUM"], reverse=True)
    return out


def _by_advisor_and_tier(ds: Datastore) -> list[dict]:
    by_pair: dict[tuple[str, str], list[float]] = defaultdict(list)
    for hh in ds.households.values():
        by_pair[(hh["primaryAdvisorId"], hh["tier"])].append(float(hh.get("totalAUM", 0.0)))
    out: list[dict] = []
    for advisor_id, advisor in ds.advisors.items():
        for tier in TIER_ORDER:
            vals = by_pair.get((advisor_id, tier), [])
            total = sum(vals)
            count = len(vals)
            if count == 0:
                continue
            out.append({
                "advisorId": advisor_id,
                "advisorName": advisor["name"],
                "tier": tier,
                "householdCount": count,
                "totalAUM": round(total, 2),
            })
    return out


def _case_summary(ds: Datastore) -> dict:
    by_status: dict[str, int] = {"New": 0, "In Process": 0, "On Hold": 0, "Closed": 0}
    by_priority: dict[str, int] = {"High": 0, "Medium": 0, "Low": 0}
    by_origin: dict[str, int] = {"Phone": 0, "Email": 0, "Web": 0}
    total = 0
    for case in ds.cases.values():
        total += 1
        by_status[case["status"]] = by_status.get(case["status"], 0) + 1
        by_priority[case["priority"]] = by_priority.get(case["priority"], 0) + 1
        by_origin[case["origin"]] = by_origin.get(case["origin"], 0) + 1
    return {
        "byStatus": by_status,
        "byPriority": by_priority,
        "byOrigin": by_origin,
        "total": total,
    }


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _cases_aging(ds: Datastore, today: date) -> list[dict]:
    """Aging buckets across OPEN cases only."""
    now = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
    buckets: dict[str, list[float]] = {"0-7d": [], "7-30d": [], "30+d": []}
    for case in ds.cases.values():
        if case["status"] == "Closed":
            continue
        created = _parse_iso(case["createdDate"])
        age = max(0.0, (now - created).total_seconds() / 86400.0)
        if age <= 7:
            bucket = "0-7d"
        elif age <= 30:
            bucket = "7-30d"
        else:
            bucket = "30+d"
        buckets[bucket].append(age)
    out: list[dict] = []
    for name in ["0-7d", "7-30d", "30+d"]:
        ages = buckets[name]
        avg = (sum(ages) / len(ages)) if ages else 0.0
        out.append({
            "bucket": name,
            "count": len(ages),
            "avgAgeDays": round(avg, 2),
        })
    return out


def build(ds: Datastore, today: date) -> None:
    ds.analytics_cache = {
        "salesforce:aum-by-tier": _by_tier(ds),
        "salesforce:aum-by-advisor": _by_advisor(ds),
        "salesforce:aum-by-advisor-and-tier": _by_advisor_and_tier(ds),
        "servicecloud:case-summary": _case_summary(ds),
        "servicecloud:cases-aging": _cases_aging(ds, today),
    }
    logger.info("Analytics cache built")
