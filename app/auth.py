"""Bearer-token validation exposed as FastAPI dependencies.

Each vendor mock accepts the same auth shape as its real-world counterpart:

- Salesforce FSC / Service Cloud: ``Authorization: Bearer <READ_TOKEN>``
  (simple bearer; the production migration uses CData's Salesforce-native
  driver, which handles its own SOQL/REST auth.)
- Schwab Trader API:              ``Authorization: Bearer <access_token>``
  Token issued by ``POST /schwab/v1/oauth/token``.
- eMoney Advisor:                 ``Authorization: Bearer <access_token>``
  PLUS ``API-Key: <key>``. Token issued by ``POST /emoney/connect/token``.
- Orion Advisor Solutions:        ``Authorization: Session <access_token>``
  (note: ``Session``, not ``Bearer``). Token issued by
  ``POST /orion/api/v1/Security/Token``.

All vendor token endpoints return the configured ``READ_TOKEN`` as the
``access_token``. The shape matches real vendor auth, so a CData connector
profile built against this mock works unchanged against the real vendor
host (after a base-URL swap).
"""

from __future__ import annotations

from fastapi import Header, HTTPException, status

from . import config


def _extract_token_with_scheme(authorization: str | None, scheme: str) -> str:
    """Parse ``Authorization: <scheme> <token>``. Raises 401 on mismatch."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": scheme},
        )
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != scheme.lower():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authorization header must use scheme '{scheme}'",
            headers={"WWW-Authenticate": scheme},
        )
    return parts[1].strip()


def _verify_read_token(token: str, scheme: str) -> None:
    expected = config.settings.read_token
    if not expected or token != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
            headers={"WWW-Authenticate": scheme},
        )


async def require_read_token(authorization: str | None = Header(default=None)) -> None:
    """Salesforce FSC / Service Cloud / Schwab — ``Authorization: Bearer <token>``."""
    token = _extract_token_with_scheme(authorization, "Bearer")
    _verify_read_token(token, "Bearer")


async def require_admin_token(authorization: str | None = Header(default=None)) -> None:
    """``/admin/*`` endpoints — separate admin bearer token."""
    token = _extract_token_with_scheme(authorization, "Bearer")
    expected = config.settings.admin_token
    if not expected or token != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_emoney_auth(
    authorization: str | None = Header(default=None),
    api_key: str | None = Header(default=None, alias="API-Key"),
) -> None:
    """eMoney — ``Authorization: Bearer <token>`` **and** ``API-Key: <key>``.

    The real eMoney API requires both. The mock validates the bearer matches
    the issued ``READ_TOKEN`` and that an ``API-Key`` header is present (any
    non-empty value is accepted, mirroring how an integration would supply
    its issued key).
    """
    token = _extract_token_with_scheme(authorization, "Bearer")
    _verify_read_token(token, "Bearer")
    if not api_key or not api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing 'API-Key' header",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_orion_session(authorization: str | None = Header(default=None)) -> None:
    """Orion — ``Authorization: Session <token>`` (note: NOT Bearer)."""
    token = _extract_token_with_scheme(authorization, "Session")
    _verify_read_token(token, "Session")
