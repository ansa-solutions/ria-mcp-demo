"""Precompute common Orion ``POST /Reporting/Scope`` answers.

This cache is **Orion-specific** — it applies Orion's vendor-level discrepancy
adjustments (Smith pending-dividend; Rodriguez closed-from-Orion) so that
``Reporting/Scope`` and ``Portfolio/Accounts`` are internally consistent.
Salesforce / Service Cloud analytics live in ``analytics_cache.py`` and use
canonical values.

Keyed by ``{entity}:{entityId}:{calc}:{asOfDate or dateRange}``. The Orion
router looks up the cache first and falls back to a live compute path for
uncommon combinations.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from ..datastore import Datastore
from . import heroes

logger = logging.getLogger(__name__)


def _latest_balance(ds: Datastore, account_id: str) -> float:
    balances = ds.daily_balances.get(account_id, {})
    if not balances:
        return 0.0
    return float(balances[max(balances.keys())]["marketValue"])


def _value_on_or_before(ds: Datastore, account_id: str, asof: date) -> float:
    balances = ds.daily_balances.get(account_id, {})
    if not balances:
        return 0.0
    asof_str = asof.isoformat()
    eligible = [k for k in balances if k <= asof_str]
    if not eligible:
        return 0.0
    return float(balances[max(eligible)]["marketValue"])


def _orion_status_for(account: dict) -> str:
    """Mirror of to_orion.orion_account_status to avoid the transformer dep."""
    if account["id"] == heroes.RODRIGUEZ_DISCREPANCY_ACCOUNT_ID:
        return "Closed"
    return account["status"]


def _orion_value_at(ds: Datastore, account: dict, asof: date, today: date) -> float:
    base = _value_on_or_before(ds, account["id"], asof)
    # The Smith pending-dividend discrepancy only applies to current-day Orion view.
    if account["id"] == heroes.SMITH_DISCREPANCY_ACCOUNT_ID and asof >= today:
        base -= heroes.SMITH_DISCREPANCY_ORION_MINUS
    return base


def _account_value_for_household(
    ds: Datastore, hh_id: str, asof: date, today: date | None = None
) -> float:
    today = today or asof
    total = 0.0
    for acct_id in ds.accounts_by_household.get(hh_id, []):
        acct = ds.accounts.get(acct_id, {})
        if _orion_status_for(acct) != "Active":
            continue
        total += _orion_value_at(ds, acct, asof, today)
    return round(total, 2)


def _twr(ds: Datastore, hh_id: str, start: date, end: date, today: date | None = None) -> float:
    """Trailing TWR approximation: (end - start) / start. Net flows assumed 0."""
    today = today or end
    start_v = _account_value_for_household(ds, hh_id, start, today)
    end_v = _account_value_for_household(ds, hh_id, end, today)
    if start_v <= 0:
        return 0.0
    return round((end_v - start_v) / start_v, 6)


def _net_flows(ds: Datastore, hh_id: str, start: date, end: date) -> float:
    """Sum of DailyBalance.netFlows across the household's Orion-active accounts."""
    total = 0.0
    s = start.isoformat()
    e = end.isoformat()
    for acct_id in ds.accounts_by_household.get(hh_id, []):
        acct = ds.accounts.get(acct_id, {})
        if _orion_status_for(acct) != "Active":
            continue
        for d_iso, bal in ds.daily_balances.get(acct_id, {}).items():
            if s <= d_iso <= e:
                total += float(bal.get("netFlows", 0.0))
    return round(total, 2)


def build(ds: Datastore, today: date) -> None:
    """Populate ``ds.reporting_cache`` with common Household scopes."""
    cache: dict[str, dict] = {}
    one_year_ago = today - timedelta(days=365)
    qtd_start = date(today.year, ((today.month - 1) // 3) * 3 + 1, 1)

    for hh_id in ds.households:
        # AccountValue, AsOf=today
        cache[f"household:{hh_id}:AccountValue:asof:{today.isoformat()}"] = {
            "entity": "Household",
            "entityId": hh_id,
            "calculation": "AccountValue",
            "name": "AUM",
            "asOfDate": today.isoformat(),
            "value": _account_value_for_household(ds, hh_id, today, today),
        }
        # Performance TWR_1Y
        cache[f"household:{hh_id}:Performance:TWR:trailingOneYear:{today.isoformat()}"] = {
            "entity": "Household",
            "entityId": hh_id,
            "calculation": "Performance",
            "name": "TWR_1Y",
            "performanceOption": {
                "calculationMethod": "TWR",
                "annualize": True,
                "calcGrossOfFees": False,
            },
            "dateRange": {"quickDate": "TrailingOneYear",
                          "start": one_year_ago.isoformat(),
                          "end": today.isoformat()},
            "value": _twr(ds, hh_id, one_year_ago, today, today),
        }
        # NetFlows QTD
        cache[f"household:{hh_id}:ContributionWithdrawal:QTD:{today.isoformat()}"] = {
            "entity": "Household",
            "entityId": hh_id,
            "calculation": "ContributionWithdrawal",
            "name": "NetFlows_QTD",
            "dateRange": {"quickDate": "QuarterToDate",
                          "start": qtd_start.isoformat(),
                          "end": today.isoformat()},
            "value": _net_flows(ds, hh_id, qtd_start, today),
        }

    ds.reporting_cache = cache
    logger.info("Reporting cache built: %d entries", len(cache))
