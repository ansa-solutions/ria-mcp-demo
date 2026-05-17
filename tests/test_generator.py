"""Phase 3 tests: generator runs, is deterministic, produces hero presence + counts."""

from __future__ import annotations

import time

import pytest

from app import datastore as datastore_module
from app.services import generator
from app.services.heroes import HERO_SPECS


@pytest.fixture(scope="module")
def regen_summary():
    return generator.regenerate_world(seed=42, persist=False)


@pytest.fixture(scope="module")
def ds(regen_summary):
    return datastore_module.get()


def test_regen_summary_basic_shape(regen_summary):
    assert regen_summary.seed == 42
    assert regen_summary.durationSeconds < 30.0  # spec budget
    assert regen_summary.counts["households"] == 25
    assert regen_summary.counts["advisors"] == 5
    assert regen_summary.counts["cases"] == 8
    assert regen_summary.counts["discrepancies"] == 3


def test_all_heroes_present_with_correct_specs(ds):
    expected = {spec.id: (spec.name, spec.tier) for spec in HERO_SPECS}
    for hh_id, (name, tier) in expected.items():
        assert hh_id in ds.households, f"missing hero {hh_id}"
        hh = ds.households[hh_id]
        assert hh["name"] == name
        assert hh["tier"] == tier
        assert hh["isHero"] is True


def test_hero_aum_matches_locked_specs_within_one_cent(ds):
    expected_aum = {
        "hh-smith": 2_400_000.0,
        "hh-chen": 5_100_000.0,
        "hh-rodriguez": 890_000.0,
        "hh-johnson": 1_700_000.0,
        "hh-park": 340_000.0,
    }
    for hh_id, target in expected_aum.items():
        actual = ds.households[hh_id]["totalAUM"]
        assert abs(actual - target) < 0.01, f"{hh_id} totalAUM={actual} expected={target}"


def test_background_tier_distribution(ds):
    bg_households = [hh for hh_id, hh in ds.households.items()
                     if hh_id.startswith("hh-bg")]
    assert len(bg_households) == 20
    tier_counts = {"Platinum": 0, "Gold": 0, "Silver": 0, "Bronze": 0}
    for hh in bg_households:
        tier_counts[hh["tier"]] += 1
    assert tier_counts == {"Platinum": 2, "Gold": 6, "Silver": 8, "Bronze": 4}


def test_advisors_have_stable_ids(ds):
    expected_advisor_ids = {"adv-chen", "adv-rodriguez", "adv-wright",
                            "adv-okafor", "adv-bauer"}
    assert set(ds.advisors.keys()) == expected_advisor_ids


def test_smith_has_three_accounts_with_specific_custodial_numbers(ds):
    smith_accts = ds.accounts_by_household["hh-smith"]
    assert len(smith_accts) == 3
    custodials = {ds.accounts[a]["custodialAccountNumber"] for a in smith_accts}
    assert custodials == {"850-123456", "850-234567", "850-345678"}


def test_each_account_has_three_years_of_daily_history(ds):
    for acct_id, daily in ds.daily_balances.items():
        assert len(daily) == generator.TRADING_DAYS, f"{acct_id} has {len(daily)} days"


def test_each_account_has_holdings_and_transactions(ds):
    for acct_id in ds.accounts:
        holdings_for_acct = [h for h in ds.holdings.values() if h["accountId"] == acct_id]
        txns_for_acct = ds.transactions_by_account.get(acct_id, [])
        assert len(holdings_for_acct) > 0, f"{acct_id} has no holdings"
        assert len(txns_for_acct) > 0, f"{acct_id} has no transactions"


def test_hero_plans_present(ds):
    # Smith has base + what-if (2 plans)
    smith_plans = [p for p in ds.plans.values() if p["clientId"] == "c-smith-john"]
    assert len(smith_plans) == 2
    smith_plan_names = {p["planName"] for p in smith_plans}
    assert smith_plan_names == {"Base Facts", "What-If: Retire at 60"}

    # Smith base plan: probability 0.87
    base_plan = next(p for p in smith_plans if p["planName"] == "Base Facts")
    assert base_plan["probabilityOfSuccess"] == 0.87

    # Chen has 1 plan (no what-if), probability 0.94
    chen_plans = [p for p in ds.plans.values() if p["clientId"] == "c-chen-robert"]
    assert len(chen_plans) == 1
    assert chen_plans[0]["probabilityOfSuccess"] == 0.94

    # Rodriguez has 2 (base + what-if), probability 0.72 on base
    rod_plans = [p for p in ds.plans.values() if p["clientId"] == "c-rodriguez-maria"]
    assert len(rod_plans) == 2
    rod_base = next(p for p in rod_plans if p["planName"] == "Base Facts")
    assert rod_base["probabilityOfSuccess"] == 0.72


def test_chen_has_three_canonical_goals(ds):
    chen_goals = [g for g in ds.goals.values() if g["householdId"] == "hh-chen"]
    assert len(chen_goals) == 3
    names = {g["name"] for g in chen_goals}
    assert "Legacy Gift — Memorial Hospital" in names


def test_eight_cases_with_one_to_three_comments_each(ds):
    assert len(ds.cases) == 8
    for case_id in ds.cases:
        comments = ds.case_comments.get(case_id, [])
        assert 1 <= len(comments) <= 3, f"{case_id} has {len(comments)} comments"


def test_three_discrepancies_recorded_with_hero_households(ds):
    assert len(ds.discrepancies) == 3
    affected = {d["affectedHouseholdId"] for d in ds.discrepancies}
    assert affected == {"hh-smith", "hh-chen", "hh-rodriguez"}
    kinds = {d["kind"] for d in ds.discrepancies}
    assert kinds == {"balance_mismatch", "missing_goal", "status_mismatch"}


def test_reporting_cache_has_household_entries(ds):
    # At minimum, an AccountValue entry per household for today.
    today_keys = [k for k in ds.reporting_cache if ":AccountValue:asof:" in k]
    assert len(today_keys) == 25


def test_analytics_cache_has_expected_keys(ds):
    expected_keys = {
        "salesforce:aum-by-tier",
        "salesforce:aum-by-advisor",
        "salesforce:aum-by-advisor-and-tier",
        "servicecloud:case-summary",
        "servicecloud:cases-aging",
    }
    assert set(ds.analytics_cache.keys()) == expected_keys


def test_regen_is_deterministic_same_seed_same_state():
    """Two regens with the same seed must produce byte-identical canonical state."""
    s1 = generator.regenerate_world(seed=42, persist=False)
    ds_a = datastore_module.get()
    snap_a = {
        "households": ds_a.households,
        "clients": ds_a.clients,
        "advisors": ds_a.advisors,
        "accounts": ds_a.accounts,
        "holdings": ds_a.holdings,
        "dailyBalances": ds_a.daily_balances,
        "transactions": ds_a.transactions,
        "plans": ds_a.plans,
        "goals": ds_a.goals,
        "cases": ds_a.cases,
        "caseComments": ds_a.case_comments,
        "discrepancies": ds_a.discrepancies,
        "reportingCache": ds_a.reporting_cache,
        "analyticsCache": ds_a.analytics_cache,
    }
    # copy because the second regen mutates the singleton
    import copy
    snap_a_copy = copy.deepcopy(snap_a)

    s2 = generator.regenerate_world(seed=42, persist=False)
    ds_b = datastore_module.get()
    snap_b = {
        "households": ds_b.households,
        "clients": ds_b.clients,
        "advisors": ds_b.advisors,
        "accounts": ds_b.accounts,
        "holdings": ds_b.holdings,
        "dailyBalances": ds_b.daily_balances,
        "transactions": ds_b.transactions,
        "plans": ds_b.plans,
        "goals": ds_b.goals,
        "cases": ds_b.cases,
        "caseComments": ds_b.case_comments,
        "discrepancies": ds_b.discrepancies,
        "reportingCache": ds_b.reporting_cache,
        "analyticsCache": ds_b.analytics_cache,
    }
    assert snap_a_copy == snap_b


def test_regen_completes_under_thirty_seconds():
    start = time.monotonic()
    generator.regenerate_world(seed=42, persist=False)
    duration = time.monotonic() - start
    assert duration < 30.0, f"regen took {duration:.2f}s, exceeds 30s budget"
