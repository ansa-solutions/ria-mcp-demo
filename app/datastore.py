"""Module-level in-memory singleton holding the loaded snapshot.

The Datastore holds raw dicts keyed by entity ID. Pydantic models defined in
``app.models.core`` are validated on the way in (during snapshot hydration) and
serialized back out via ``model_dump``. Storing plain dicts at rest keeps reads
zero-cost and avoids re-validation per request.

The singleton is swapped atomically by ``swap()`` on regenerate so requests in
flight see a consistent view.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import RLock
from typing import Any


@dataclass
class Datastore:
    households: dict[str, Any] = field(default_factory=dict)
    clients: dict[str, Any] = field(default_factory=dict)
    advisors: dict[str, Any] = field(default_factory=dict)
    accounts: dict[str, Any] = field(default_factory=dict)
    holdings: dict[str, Any] = field(default_factory=dict)
    # daily_balances: account_id -> {iso_date_str -> DailyBalance dict}
    daily_balances: dict[str, dict[str, Any]] = field(default_factory=dict)
    transactions: dict[str, Any] = field(default_factory=dict)
    plans: dict[str, Any] = field(default_factory=dict)
    cases: dict[str, Any] = field(default_factory=dict)
    # case_comments: case_id -> [CaseComment dict]
    case_comments: dict[str, list[Any]] = field(default_factory=dict)
    goals: dict[str, Any] = field(default_factory=dict)
    discrepancies: list[Any] = field(default_factory=list)
    reporting_cache: dict[str, Any] = field(default_factory=dict)
    analytics_cache: dict[str, Any] = field(default_factory=dict)

    last_regenerated_at: datetime | None = None
    seed: int | None = None
    version: int = 3

    # Indices, rebuilt by ``rebuild_indices`` after hydration.
    accounts_by_household: dict[str, list[str]] = field(default_factory=dict)
    holdings_by_account: dict[str, list[str]] = field(default_factory=dict)
    cases_by_household: dict[str, list[str]] = field(default_factory=dict)
    households_by_advisor: dict[str, list[str]] = field(default_factory=dict)
    households_by_tier: dict[str, list[str]] = field(default_factory=dict)
    plans_by_client: dict[str, list[str]] = field(default_factory=dict)
    goals_by_household: dict[str, list[str]] = field(default_factory=dict)
    transactions_by_account: dict[str, list[str]] = field(default_factory=dict)
    clients_by_household: dict[str, list[str]] = field(default_factory=dict)

    def is_empty(self) -> bool:
        return self.last_regenerated_at is None and not self.households

    def rebuild_indices(self) -> None:
        self.accounts_by_household = {}
        self.holdings_by_account = {}
        self.cases_by_household = {}
        self.households_by_advisor = {}
        self.households_by_tier = {}
        self.plans_by_client = {}
        self.goals_by_household = {}
        self.transactions_by_account = {}
        self.clients_by_household = {}

        for hh_id, hh in self.households.items():
            advisor_id = hh.get("primaryAdvisorId") if isinstance(hh, dict) else None
            tier = hh.get("tier") if isinstance(hh, dict) else None
            if advisor_id:
                self.households_by_advisor.setdefault(advisor_id, []).append(hh_id)
            if tier:
                self.households_by_tier.setdefault(tier, []).append(hh_id)

        for client_id, client in self.clients.items():
            hh_id = client.get("householdId") if isinstance(client, dict) else None
            if hh_id:
                self.clients_by_household.setdefault(hh_id, []).append(client_id)

        for acct_id, acct in self.accounts.items():
            hh_id = acct.get("householdId") if isinstance(acct, dict) else None
            if hh_id:
                self.accounts_by_household.setdefault(hh_id, []).append(acct_id)

        for holding_id, holding in self.holdings.items():
            acct_id = holding.get("accountId") if isinstance(holding, dict) else None
            if acct_id:
                self.holdings_by_account.setdefault(acct_id, []).append(holding_id)

        for case_id, case in self.cases.items():
            hh_id = case.get("householdId") if isinstance(case, dict) else None
            if hh_id:
                self.cases_by_household.setdefault(hh_id, []).append(case_id)

        for plan_id, plan in self.plans.items():
            client_id = plan.get("clientId") if isinstance(plan, dict) else None
            if client_id:
                self.plans_by_client.setdefault(client_id, []).append(plan_id)

        for goal_id, goal in self.goals.items():
            hh_id = goal.get("householdId") if isinstance(goal, dict) else None
            if hh_id:
                self.goals_by_household.setdefault(hh_id, []).append(goal_id)

        for txn_id, txn in self.transactions.items():
            acct_id = txn.get("accountId") if isinstance(txn, dict) else None
            if acct_id:
                self.transactions_by_account.setdefault(acct_id, []).append(txn_id)


_DATASTORE: Datastore = Datastore()
_LOCK = RLock()


def get() -> Datastore:
    """Return the current datastore singleton."""
    return _DATASTORE


def swap(new_datastore: Datastore) -> None:
    """Atomically replace the singleton with a freshly built one."""
    global _DATASTORE
    with _LOCK:
        _DATASTORE = new_datastore
