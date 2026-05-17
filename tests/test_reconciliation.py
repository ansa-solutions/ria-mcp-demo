"""Phase 3 reconciliation tests: cross-system invariants hold at the canonical layer.

Vendor-level discrepancies (Schwab vs Orion balance for Smith, etc.) are
applied at the transformer layer in Phase 4. Here we only verify that the
canonical world is internally consistent.
"""

from __future__ import annotations

import pytest

from app import datastore as datastore_module
from app.services import generator
from app.services.heroes import HERO_SPECS


@pytest.fixture(scope="module")
def ds():
    generator.regenerate_world(seed=42, persist=False)
    return datastore_module.get()


def test_household_total_aum_equals_sum_of_latest_active_balances(ds):
    for hh_id, hh in ds.households.items():
        active_accts = [a for a in ds.accounts_by_household.get(hh_id, [])
                        if ds.accounts[a]["status"] == "Active"]
        expected = 0.0
        for acct_id in active_accts:
            balances = ds.daily_balances.get(acct_id, {})
            if not balances:
                continue
            latest_iso = max(balances.keys())
            expected += balances[latest_iso]["marketValue"]
        assert abs(hh["totalAUM"] - round(expected, 2)) < 0.01, (
            f"{hh_id} totalAUM={hh['totalAUM']} expected={round(expected, 2)}"
        )


def test_every_account_resolves_to_an_existing_household(ds):
    for acct_id, acct in ds.accounts.items():
        assert acct["householdId"] in ds.households, f"{acct_id} → orphan household"


def test_every_client_resolves_to_an_existing_household(ds):
    for client_id, client in ds.clients.items():
        assert client["householdId"] in ds.households, f"{client_id} → orphan household"


def test_every_account_primary_owner_resolves_to_a_client(ds):
    for acct_id, acct in ds.accounts.items():
        owner = acct["primaryOwnerId"]
        assert owner in ds.clients, f"{acct_id} → orphan primaryOwnerId {owner}"


def test_every_case_resolves_to_household_and_client(ds):
    for case_id, case in ds.cases.items():
        assert case["householdId"] in ds.households, f"{case_id} → orphan household"
        assert case["primaryClientId"] in ds.clients, f"{case_id} → orphan client"


def test_every_holding_resolves_to_an_account(ds):
    for holding_id, holding in ds.holdings.items():
        assert holding["accountId"] in ds.accounts, f"{holding_id} → orphan account"


def test_every_plan_client_exists(ds):
    for plan_id, plan in ds.plans.items():
        assert plan["clientId"] in ds.clients, f"{plan_id} → orphan client"


def test_unique_custodial_account_numbers(ds):
    seen: set[str] = set()
    for acct_id, acct in ds.accounts.items():
        num = acct["custodialAccountNumber"]
        assert num not in seen, f"duplicate custodialAccountNumber {num} on {acct_id}"
        seen.add(num)


def test_schwab_account_hash_is_deterministic(ds):
    """Same custodial number → same hash, and hash is a 24-char hex-upper string."""
    by_custodial: dict[str, set[str]] = {}
    for acct in ds.accounts.values():
        by_custodial.setdefault(acct["custodialAccountNumber"], set()).add(acct["schwabAccountHash"])
    for custodial, hashes in by_custodial.items():
        assert len(hashes) == 1, f"{custodial} → multiple hashes {hashes}"
        h = next(iter(hashes))
        assert len(h) == 24 and h.isupper()


def test_seeded_discrepancies_are_present_and_specific(ds):
    by_id = {d["id"]: d for d in ds.discrepancies}
    assert {"disc-smith-balance", "disc-chen-goal", "disc-rodriguez-account"} <= set(by_id)
    assert by_id["disc-smith-balance"]["systemsInvolved"] == ["Schwab", "Orion"]
    assert by_id["disc-chen-goal"]["systemsInvolved"] == ["eMoney", "Salesforce"]
    assert by_id["disc-rodriguez-account"]["systemsInvolved"] == ["Schwab", "Orion", "ServiceCloud"]


def test_chen_canonical_has_all_three_goals_including_the_one_dropped_from_salesforce(ds):
    """Canonical truth keeps all 3 Chen goals; Salesforce transformer drops one (Phase 4)."""
    chen_goal_names = {g["name"] for g in ds.goals.values()
                       if g["householdId"] == "hh-chen"}
    assert len(chen_goal_names) == 3
    assert "Legacy Gift — Memorial Hospital" in chen_goal_names


def test_rodriguez_discrepancy_account_is_canonical_active(ds):
    """The 850-555222 account is canonical Active; Orion will report Closed (Phase 4)."""
    acct = ds.accounts["acct-rodriguez-joint-inherited"]
    assert acct["status"] == "Active"
    assert acct["custodialAccountNumber"] == "850-555222"


def test_aum_by_tier_sums_to_grand_total(ds):
    grand_total = sum(hh["totalAUM"] for hh in ds.households.values())
    by_tier = ds.analytics_cache["salesforce:aum-by-tier"]
    tier_sum = sum(row["totalAUM"] for row in by_tier)
    assert abs(tier_sum - grand_total) < 0.01


def test_aum_by_advisor_sums_to_grand_total(ds):
    grand_total = sum(hh["totalAUM"] for hh in ds.households.values())
    by_advisor = ds.analytics_cache["salesforce:aum-by-advisor"]
    adv_sum = sum(row["totalAUM"] for row in by_advisor)
    assert abs(adv_sum - grand_total) < 0.01


def test_aum_by_advisor_and_tier_aggregates_match_breakdowns(ds):
    by_tier_map = {r["tier"]: r["totalAUM"] for r in ds.analytics_cache["salesforce:aum-by-tier"]}
    by_advisor_map = {r["advisorId"]: r["totalAUM"]
                      for r in ds.analytics_cache["salesforce:aum-by-advisor"]}
    cross = ds.analytics_cache["salesforce:aum-by-advisor-and-tier"]

    tier_from_cross: dict[str, float] = {}
    advisor_from_cross: dict[str, float] = {}
    for r in cross:
        tier_from_cross[r["tier"]] = tier_from_cross.get(r["tier"], 0.0) + r["totalAUM"]
        advisor_from_cross[r["advisorId"]] = (
            advisor_from_cross.get(r["advisorId"], 0.0) + r["totalAUM"]
        )

    for tier, total in by_tier_map.items():
        # Only assert when there's mass on this tier
        if total > 0:
            assert abs(tier_from_cross.get(tier, 0.0) - total) < 0.01

    for advisor_id, total in by_advisor_map.items():
        if total > 0:
            assert abs(advisor_from_cross.get(advisor_id, 0.0) - total) < 0.01


def test_case_summary_counts_sum_correctly(ds):
    summary = ds.analytics_cache["servicecloud:case-summary"]
    assert summary["total"] == sum(summary["byStatus"].values())
    assert summary["total"] == sum(summary["byPriority"].values())
    assert summary["total"] == sum(summary["byOrigin"].values())
    assert summary["total"] == len(ds.cases)


def test_cases_aging_buckets_sum_to_total_open_cases(ds):
    aging = ds.analytics_cache["servicecloud:cases-aging"]
    aging_total = sum(b["count"] for b in aging)
    open_cases = sum(1 for c in ds.cases.values() if c["status"] != "Closed")
    assert aging_total == open_cases
