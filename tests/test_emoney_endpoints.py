"""Phase 4 — eMoney endpoint tests."""

from __future__ import annotations


def test_emoney_clients_requires_auth(client):
    r = client.get("/emoney/clients")
    assert r.status_code == 401


def test_clients_list_returns_primary_household_members(client, emoney_headers):
    r = client.get("/emoney/clients", headers=emoney_headers)
    assert r.status_code == 200
    rows = r.json()
    # 25 households × 1 Primary each = 25.
    assert len(rows) == 25


def test_client_detail(client, emoney_headers):
    r = client.get("/emoney/clients/c-smith-john", headers=emoney_headers)
    body = r.json()
    assert body["firstName"] == "John"
    assert body["externalId"] == "HHID-SMITH"


def test_client_404(client, emoney_headers):
    r = client.get("/emoney/clients/c-missing", headers=emoney_headers)
    assert r.status_code == 404


def test_client_assets_lists_accounts(client, emoney_headers):
    r = client.get("/emoney/clients/c-smith-john/assets", headers=emoney_headers)
    rows = r.json()
    # John is primaryOwner on Smith IRA + Smith Joint
    assert len(rows) >= 2
    custodials = {row["sourceSystemId"] for row in rows}
    assert "850-123456" in custodials
    assert "850-234567" in custodials


def test_client_networth(client, emoney_headers):
    r = client.get("/emoney/clients/c-smith-john/networth", headers=emoney_headers)
    body = r.json()
    assert body["assets"] > 0
    assert body["liabilities"] == 0
    assert body["net"] == body["assets"]


def test_client_plans_list(client, emoney_headers):
    r = client.get("/emoney/clients/c-smith-john/plans", headers=emoney_headers)
    rows = r.json()
    assert len(rows) == 2
    names = {p["planName"] for p in rows}
    assert names == {"Base Facts", "What-If: Retire at 60"}
    base = next(p for p in rows if p["planName"] == "Base Facts")
    assert base["probabilityOfSuccess"] == 0.87
    assert base["planType"] == "BaseFacts"


def test_client_plan_detail_includes_goals(client, emoney_headers):
    plans = client.get("/emoney/clients/c-smith-john/plans", headers=emoney_headers).json()
    base_id = next(p["planId"] for p in plans if p["planName"] == "Base Facts")
    r = client.get(f"/emoney/clients/c-smith-john/plans/{base_id}",
                   headers=emoney_headers)
    body = r.json()
    assert len(body["goals"]) >= 2
    names = {g["name"] for g in body["goals"]}
    assert "Lake House" in names


def test_chen_emoney_goals_include_all_three(client, emoney_headers):
    """Chen's eMoney plan returns 3 goals; Salesforce drops one (seeded discrepancy)."""
    r = client.get("/emoney/clients/c-chen-robert/expenses?isGoal=true",
                   headers=emoney_headers)
    names = {g["name"] for g in r.json()}
    assert len(names) == 3
    assert "Legacy Gift — Memorial Hospital" in names


def test_expenses_isGoal_false_excludes_plan_goals(client, emoney_headers):
    r = client.get("/emoney/clients/c-smith-john/expenses?isGoal=false",
                   headers=emoney_headers)
    rows = r.json()
    assert all(not row["isGoal"] for row in rows)


def test_incomes_returns_synthesized_salary(client, emoney_headers):
    r = client.get("/emoney/clients/c-smith-john/incomes", headers=emoney_headers)
    rows = r.json()
    assert len(rows) >= 1
    assert rows[0]["type"] in {"Salary", "PensionSocialSecurity"}
