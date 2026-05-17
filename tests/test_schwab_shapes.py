"""Phase 4 — Schwab Trader API endpoint + shape tests.

The community OpenAPI spec at github.com/Patch-Code-Prosperity/Schwab-API-Sandbox
isn't cloned here; we validate response shape with Pydantic instead. Deviation
noted in the deferred-work summary.
"""

from __future__ import annotations

from datetime import date, timedelta

from app.models import schwab as sw
from app.services import heroes


def test_account_numbers_requires_auth(client):
    r = client.get("/schwab/trader/v1/accounts/accountNumbers")
    assert r.status_code == 401


def test_account_numbers_returns_mapping_for_every_account(client, read_headers):
    r = client.get("/schwab/trader/v1/accounts/accountNumbers", headers=read_headers)
    rows = r.json()
    # 25 households, varied account count per household; expect >= 25.
    assert len(rows) >= 25
    for row in rows:
        sw.AccountNumberMapping.model_validate(row)


def test_accounts_list_no_positions_by_default(client, read_headers):
    r = client.get("/schwab/trader/v1/accounts", headers=read_headers)
    rows = r.json()
    for row in rows:
        parsed = sw.AccountResponse.model_validate(row)
        assert parsed.securitiesAccount.positions is None


def test_accounts_list_with_positions(client, read_headers):
    r = client.get("/schwab/trader/v1/accounts?fields=positions", headers=read_headers)
    for row in r.json():
        parsed = sw.AccountResponse.model_validate(row)
        assert parsed.securitiesAccount.positions is not None


def test_get_single_account_by_hash(client, read_headers):
    # Fetch a real hash from the mapping endpoint
    mapping = client.get("/schwab/trader/v1/accounts/accountNumbers",
                         headers=read_headers).json()
    smith_ira = next(r for r in mapping if r["accountNumber"] == "850-123456")
    r = client.get(f"/schwab/trader/v1/accounts/{smith_ira['hashValue']}?fields=positions",
                   headers=read_headers)
    assert r.status_code == 200
    parsed = sw.AccountResponse.model_validate(r.json())
    assert parsed.securitiesAccount.accountNumber == "850-123456"
    assert parsed.securitiesAccount.positions
    assert parsed.securitiesAccount.type == "IRA"


def test_account_404_for_unknown_hash(client, read_headers):
    r = client.get("/schwab/trader/v1/accounts/NOT_A_REAL_HASH", headers=read_headers)
    assert r.status_code == 404


def test_smith_schwab_balance_exceeds_orion_by_seeded_delta(client, read_headers, orion_headers):
    """Seeded discrepancy: Schwab's Smith IRA balance > Orion's by $1,247.50."""
    mapping = client.get("/schwab/trader/v1/accounts/accountNumbers",
                         headers=read_headers).json()
    smith_ira_hash = next(r for r in mapping if r["accountNumber"] == "850-123456")["hashValue"]
    schwab_resp = client.get(f"/schwab/trader/v1/accounts/{smith_ira_hash}",
                             headers=read_headers).json()
    schwab_val = schwab_resp["securitiesAccount"]["currentBalances"]["liquidationValue"]

    # Now look up the same account in Orion via Portfolio/Accounts (Session auth)
    orion_accts = client.get("/orion/api/v1/Portfolio/Accounts?hasValue=true",
                             headers=orion_headers).json()
    orion_smith = next(a for a in orion_accts
                       if a["custodialAccountNumber"] == "850-123456")
    orion_val = orion_smith["value"]
    assert abs((schwab_val - orion_val) - heroes.SMITH_DISCREPANCY_ORION_MINUS) < 0.01


def test_transactions_requires_start_end_and_types(client, read_headers):
    mapping = client.get("/schwab/trader/v1/accounts/accountNumbers",
                         headers=read_headers).json()
    h = mapping[0]["hashValue"]
    r = client.get(f"/schwab/trader/v1/accounts/{h}/transactions", headers=read_headers)
    assert r.status_code == 422  # Pydantic missing required query params


def test_transactions_filters_by_type(client, read_headers):
    mapping = client.get("/schwab/trader/v1/accounts/accountNumbers",
                         headers=read_headers).json()
    smith_ira = next(r for r in mapping if r["accountNumber"] == "850-123456")
    end = date.today().isoformat()
    start = (date.today() - timedelta(days=400)).isoformat()
    r = client.get(
        f"/schwab/trader/v1/accounts/{smith_ira['hashValue']}/transactions",
        params={"startDate": start, "endDate": end, "types": "DIVIDEND_OR_INTEREST"},
        headers=read_headers,
    )
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) > 0
    for row in rows:
        parsed = sw.TransactionResponse.model_validate(row)
        assert parsed.type == "DIVIDEND_OR_INTEREST"
        assert parsed.accountNumber == "850-123456"
