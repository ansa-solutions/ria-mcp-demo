"""Phase 4 — Orion endpoint tests."""

from __future__ import annotations

from app.services import heroes


def test_orion_clients_requires_auth(client):
    r = client.get("/orion/api/v1/Portfolio/Clients")
    assert r.status_code == 401


def test_authorization_user(client, orion_headers):
    r = client.get("/orion/api/v1/Authorization/User", headers=orion_headers)
    body = r.json()
    assert body["isAdvisor"] is True


def test_portfolio_clients_returns_households(client, orion_headers):
    r = client.get("/orion/api/v1/Portfolio/Clients?hasValue=true",
                   headers=orion_headers)
    rows = r.json()
    assert len(rows) == 25
    smith = next(row for row in rows if row["name"] == "The Smith Family")
    assert smith["value"] > 0


def test_portfolio_accounts_marks_rodriguez_inherited_closed(client, orion_headers):
    """Seeded discrepancy: Orion reports 850-555222 as Closed (canonical: Active)."""
    r = client.get("/orion/api/v1/Portfolio/Accounts?hasValue=false",
                   headers=orion_headers)
    matches = [a for a in r.json() if a["custodialAccountNumber"] == "850-555222"]
    assert len(matches) == 1
    assert matches[0]["status"] == "Closed"
    assert matches[0]["isActive"] is False


def test_portfolio_accounts_smith_ira_value_reduced_by_pending_dividend(
    client, orion_headers,
):
    """Seeded discrepancy: Orion Smith IRA = Schwab Smith IRA - $1,247.50."""
    r = client.get("/orion/api/v1/Portfolio/Accounts?hasValue=true",
                   headers=orion_headers)
    smith_ira = next(a for a in r.json() if a["custodialAccountNumber"] == "850-123456")
    # The canonical Smith IRA target was $950k; Orion reports ~$948,752.50.
    assert abs(smith_ira["value"] - (950_000.0 - heroes.SMITH_DISCREPANCY_ORION_MINUS)) < 0.01


def test_portfolio_assets_filter_by_account_id(client, orion_headers):
    r_acct = client.get("/orion/api/v1/Portfolio/Accounts?hasValue=true",
                        headers=orion_headers).json()
    acct = r_acct[0]
    r = client.get(f"/orion/api/v1/Portfolio/Assets?hasValue=true&accountId={acct['id']}",
                   headers=orion_headers)
    rows = r.json()
    assert len(rows) > 0
    for row in rows:
        assert row["accountId"] == acct["id"]


def test_portfolio_transactions_filter_by_account_id(client, orion_headers):
    r_acct = client.get("/orion/api/v1/Portfolio/Accounts?hasValue=true",
                        headers=orion_headers).json()
    acct = r_acct[0]
    r = client.get(f"/orion/api/v1/Portfolio/Transactions?accountId={acct['id']}",
                   headers=orion_headers)
    rows = r.json()
    assert len(rows) > 0


def test_custodians_simple(client, orion_headers):
    r = client.get("/orion/api/v1/Portfolio/Custodians/Simple", headers=orion_headers)
    rows = r.json()
    names = {c["name"] for c in rows}
    assert "Charles Schwab" in names


def test_representatives(client, orion_headers):
    r = client.get("/orion/api/v1/Portfolio/Representatives", headers=orion_headers)
    rows = r.json()
    assert len(rows) == 5


def test_reporting_scope_account_value(client, orion_headers):
    clients = client.get("/orion/api/v1/Portfolio/Clients?hasValue=true",
                         headers=orion_headers).json()
    smith = next(c for c in clients if c["name"] == "The Smith Family")
    body = {
        "entity": "Household",
        "entityIds": [smith["id"]],
        "asOfDate": None,
        "calculations": [{"type": "AccountValue", "name": "AUM"}],
    }
    r = client.post("/orion/api/v1/Reporting/Scope", json=body, headers=orion_headers)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    aum = rows[0]["results"]["AUM"]
    # Smith canonical $2.4M; Orion under-reports IRA by $1,247.50 → ~$2,398,752.50
    expected = 2_400_000.0 - heroes.SMITH_DISCREPANCY_ORION_MINUS
    assert abs(aum - expected) < 1.0


def test_reporting_scope_twr_and_netflows_return_numbers(client, orion_headers):
    clients = client.get("/orion/api/v1/Portfolio/Clients?hasValue=true",
                         headers=orion_headers).json()
    body = {
        "entity": "Household",
        "entityIds": [clients[0]["id"]],
        "asOfDate": None,
        "calculations": [
            {"type": "Performance", "name": "TWR_1Y",
             "performanceOption": {"calculationMethod": "TWR",
                                   "annualize": True, "calcGrossOfFees": False},
             "dateRange": {"quickDate": "TrailingOneYear"}},
            {"type": "ContributionWithdrawal", "name": "NetFlows_QTD",
             "dateRange": {"quickDate": "QuarterToDate"}},
        ],
    }
    r = client.post("/orion/api/v1/Reporting/Scope", json=body, headers=orion_headers)
    assert r.status_code == 200
    results = r.json()[0]["results"]
    assert isinstance(results["TWR_1Y"], (int, float))
    assert isinstance(results["NetFlows_QTD"], (int, float))


def test_billing_schedules(client, orion_headers):
    r = client.get("/orion/api/v1/Billing/Schedules", headers=orion_headers)
    assert len(r.json()) == 4


def test_billing_instances_list_and_detail(client, orion_headers):
    r = client.get("/orion/api/v1/Billing/Instances", headers=orion_headers)
    instances = r.json()
    assert len(instances) >= 1
    inst_id = instances[0]["id"]
    r2 = client.get(f"/orion/api/v1/Billing/Instances/{inst_id}", headers=orion_headers)
    assert r2.status_code == 200


def test_billing_client_list(client, orion_headers):
    instances = client.get("/orion/api/v1/Billing/Instances", headers=orion_headers).json()
    actual = next(i for i in instances if i["isMockBill"] is False)
    r = client.get(
        f"/orion/api/v1/Billing/BillGenerator/Instance/{actual['id']}/ClientList",
        headers=orion_headers,
    )
    rows = r.json()
    assert len(rows) == 25
