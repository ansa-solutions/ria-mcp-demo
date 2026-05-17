"""Phase 4 — Salesforce FSC endpoint tests."""

from __future__ import annotations


def test_households_requires_auth(client):
    r = client.get("/salesforce/v1/households")
    assert r.status_code == 401


def test_households_list_returns_all_25(client, read_headers):
    r = client.get("/salesforce/v1/households", headers=read_headers)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 25


def test_households_filter_by_tier_platinum(client, read_headers):
    r = client.get("/salesforce/v1/households?tier=Platinum", headers=read_headers)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 4  # 2 hero (Smith, Chen) + 2 background platinum
    for row in rows:
        assert row["tier"] == "Platinum"


def test_households_filter_by_advisor(client, read_headers):
    r = client.get("/salesforce/v1/households?advisorId=adv-chen", headers=read_headers)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) >= 2  # at least Smith + Johnson hero clients
    for row in rows:
        assert row["primaryAdvisorId"] == "adv-chen"


def test_households_orderby_aum_asc(client, read_headers):
    r = client.get("/salesforce/v1/households?orderBy=aum_asc", headers=read_headers)
    aums = [r["totalAUM"] for r in r.json()]
    assert aums == sorted(aums)


def test_households_limit_applies(client, read_headers):
    r = client.get("/salesforce/v1/households?limit=5", headers=read_headers)
    assert len(r.json()) == 5


def test_household_detail_smith(client, read_headers):
    r = client.get("/salesforce/v1/households/hh-smith", headers=read_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "The Smith Family"
    assert body["tier"] == "Platinum"
    assert body["memberCount"] == 2
    assert body["address"]["state"] == "IN"


def test_household_detail_404(client, read_headers):
    r = client.get("/salesforce/v1/households/hh-nope", headers=read_headers)
    assert r.status_code == 404


def test_household_members_returns_clients(client, read_headers):
    r = client.get("/salesforce/v1/households/hh-smith/members", headers=read_headers)
    rows = r.json()
    assert len(rows) == 2
    roles = {m["role"] for m in rows}
    assert roles == {"Primary", "Spouse"}


def test_household_goals_drops_chen_legacy(client, read_headers):
    r = client.get("/salesforce/v1/households/hh-chen/goals", headers=read_headers)
    assert r.status_code == 200
    names = {g["name"] for g in r.json()}
    assert "Legacy Gift — Memorial Hospital" not in names
    assert len(names) == 2  # exactly two goals visible in Salesforce


def test_household_financial_accounts_smith(client, read_headers):
    r = client.get("/salesforce/v1/households/hh-smith/financial-accounts",
                   headers=read_headers)
    rows = r.json()
    assert len(rows) == 3
    custodials = {row["custodialAccountNumber"] for row in rows}
    assert custodials == {"850-123456", "850-234567", "850-345678"}


def test_clients_get_one(client, read_headers):
    r = client.get("/salesforce/v1/clients/c-smith-john", headers=read_headers)
    body = r.json()
    assert body["firstName"] == "John"
    assert body["lastName"] == "Smith"


def test_advisors_list(client, read_headers):
    r = client.get("/salesforce/v1/advisors", headers=read_headers)
    assert r.status_code == 200
    assert len(r.json()) == 5


def test_advisor_households(client, read_headers):
    r = client.get("/salesforce/v1/advisors/adv-chen/households", headers=read_headers)
    rows = r.json()
    hh_ids = {h["id"] for h in rows}
    assert "hh-smith" in hh_ids
    assert "hh-johnson" in hh_ids


def test_aum_by_tier_sums_match_grand_total(client, read_headers):
    r_tier = client.get("/salesforce/v1/analytics/aum-by-tier", headers=read_headers)
    r_all = client.get("/salesforce/v1/households?limit=500", headers=read_headers)
    grand = sum(h["totalAUM"] for h in r_all.json())
    tier_sum = sum(row["totalAUM"] for row in r_tier.json())
    assert abs(tier_sum - grand) < 0.01


def test_aum_by_advisor_sums_match_grand_total(client, read_headers):
    r_adv = client.get("/salesforce/v1/analytics/aum-by-advisor", headers=read_headers)
    r_all = client.get("/salesforce/v1/households?limit=500", headers=read_headers)
    grand = sum(h["totalAUM"] for h in r_all.json())
    adv_sum = sum(row["totalAUM"] for row in r_adv.json())
    assert abs(adv_sum - grand) < 0.01


def test_aum_by_advisor_and_tier_aggregates_match_breakdowns(client, read_headers):
    by_tier = {row["tier"]: row["totalAUM"]
               for row in client.get("/salesforce/v1/analytics/aum-by-tier",
                                     headers=read_headers).json()}
    by_advisor = {row["advisorId"]: row["totalAUM"]
                  for row in client.get("/salesforce/v1/analytics/aum-by-advisor",
                                        headers=read_headers).json()}
    cross = client.get("/salesforce/v1/analytics/aum-by-advisor-and-tier",
                       headers=read_headers).json()

    tier_from_cross: dict[str, float] = {}
    advisor_from_cross: dict[str, float] = {}
    for r in cross:
        tier_from_cross[r["tier"]] = tier_from_cross.get(r["tier"], 0.0) + r["totalAUM"]
        advisor_from_cross[r["advisorId"]] = (
            advisor_from_cross.get(r["advisorId"], 0.0) + r["totalAUM"]
        )
    for tier, total in by_tier.items():
        if total > 0:
            assert abs(tier_from_cross.get(tier, 0.0) - total) < 0.01
    for advisor_id, total in by_advisor.items():
        if total > 0:
            assert abs(advisor_from_cross.get(advisor_id, 0.0) - total) < 0.01
