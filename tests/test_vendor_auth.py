"""Vendor-specific auth schemes and token-issuing endpoints.

Each vendor mock accepts the same auth shape as its real-world counterpart:
- Schwab : Authorization: Bearer <token>   (token from /schwab/v1/oauth/token)
- eMoney : Authorization: Bearer <token> + API-Key (token from /emoney/connect/token)
- Orion  : Authorization: Session <token>  (token from /orion/api/v1/Security/Token)

Salesforce FSC and Service Cloud retain simple Bearer per the deferred
"CData Salesforce-native driver" migration plan.
"""

from __future__ import annotations


# ----- Schwab OAuth -----

def test_schwab_token_endpoint_issues_access_token(client):
    r = client.post(
        "/schwab/v1/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": "fake-auth-code",
            "client_id": "any-client-id",
            "client_secret": "any-client-secret",
            "redirect_uri": "https://app.example.com/oauth/callback",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] > 0
    assert body["access_token"] == "test-read-token"


def test_schwab_endpoint_accepts_bearer(client, read_headers):
    r = client.get("/schwab/trader/v1/accounts/accountNumbers", headers=read_headers)
    assert r.status_code == 200


def test_schwab_endpoint_rejects_session_scheme(client):
    r = client.get(
        "/schwab/trader/v1/accounts/accountNumbers",
        headers={"Authorization": "Session test-read-token"},
    )
    assert r.status_code == 401


# ----- eMoney OAuth + API-Key -----

def test_emoney_token_endpoint_issues_access_token(client):
    r = client.post(
        "/emoney/connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": "any",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": "any.jwt.payload",
            "scope": "API",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] > 0
    assert body["access_token"] == "test-read-token"


def test_emoney_requires_both_bearer_and_api_key(client):
    # Bearer only → 401 (missing API-Key)
    r = client.get(
        "/emoney/clients",
        headers={"Authorization": "Bearer test-read-token"},
    )
    assert r.status_code == 401
    assert "API-Key" in r.json()["detail"]

    # API-Key only → 401 (missing/invalid Bearer)
    r = client.get("/emoney/clients", headers={"API-Key": "anything"})
    assert r.status_code == 401

    # Both → 200
    r = client.get(
        "/emoney/clients",
        headers={"Authorization": "Bearer test-read-token", "API-Key": "anything"},
    )
    assert r.status_code == 200


def test_emoney_api_key_value_is_not_validated_only_presence(client):
    """Mock accepts ANY non-empty API-Key value — mirrors how real eMoney
    issues a per-integration key that the consumer just supplies."""
    for k in ["short", "a-very-long-key-value-12345", "X-Y-Z"]:
        r = client.get(
            "/emoney/clients",
            headers={"Authorization": "Bearer test-read-token", "API-Key": k},
        )
        assert r.status_code == 200


# ----- Orion Session -----

def test_orion_token_endpoint_issues_session_token(client):
    # Real Orion uses Basic auth on the token endpoint; the mock accepts anything.
    r = client.post(
        "/orion/api/v1/Security/Token",
        headers={"Authorization": "Basic ZGVtbzpkZW1v"},  # base64('demo:demo')
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "Session"
    assert body["expires_in"] > 0
    assert body["access_token"] == "test-read-token"


def test_orion_endpoint_requires_session_scheme_not_bearer(client):
    # Bearer is rejected — Orion requires Session
    r = client.get(
        "/orion/api/v1/Portfolio/Clients",
        headers={"Authorization": "Bearer test-read-token"},
    )
    assert r.status_code == 401
    # Session works
    r = client.get(
        "/orion/api/v1/Portfolio/Clients",
        headers={"Authorization": "Session test-read-token"},
    )
    assert r.status_code == 200


# ----- Salesforce / Service Cloud stay on simple Bearer -----

def test_salesforce_still_uses_simple_bearer(client, read_headers):
    r = client.get("/salesforce/v1/households", headers=read_headers)
    assert r.status_code == 200


def test_servicecloud_still_uses_simple_bearer(client, read_headers):
    r = client.get("/servicecloud/v1/cases", headers=read_headers)
    assert r.status_code == 200
