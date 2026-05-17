"""Orion token endpoint mock.

Real path: ``POST https://api.orionadvisor.com/api/v1/Security/Token``
Mock path: ``POST {SERVICE_URL}/orion/api/v1/Security/Token``

Real Orion expects Basic auth (``Authorization: Basic base64(user:pass)``)
on the token request and returns ``{access_token, ...}``. Subsequent API
calls use ``Authorization: Session <access_token>`` (note: ``Session``, not
``Bearer``).

The mock accepts any Basic auth credentials and returns the configured
``READ_TOKEN`` as the access token.
"""

from __future__ import annotations

from fastapi import APIRouter, Header

from .. import config

router = APIRouter(prefix="/orion/api/v1", tags=["orion-security"])


@router.post("/Security/Token")
async def orion_token(
    authorization: str | None = Header(default=None),
) -> dict:
    """Issue an Orion ``Session`` access token. Accepts any Basic credentials."""
    return {
        "access_token": config.settings.read_token,
        "token_type": "Session",
        "expires_in": 36000,
    }
