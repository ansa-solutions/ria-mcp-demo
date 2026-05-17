"""eMoney OAuth 2.0 token endpoint mock.

Real path: ``POST https://signin-externalbeta2.emaplan.com/connect/token``
            (prod: ``https://signin.emaplan.com/connect/token``)
Mock path: ``POST {SERVICE_URL}/emoney/connect/token``

Real eMoney uses ``client_credentials`` with a JWT ``client_assertion`` signed
by an X.509 cert. The mock accepts any well-formed form-encoded request and
returns the configured ``READ_TOKEN`` as the access token. Subsequent API
calls must include both ``Authorization: Bearer <token>`` and a non-empty
``API-Key`` header.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form

from .. import config

router = APIRouter(prefix="/emoney/connect", tags=["emoney-oauth"])


@router.post("/token")
async def emoney_token(
    grant_type: Annotated[str | None, Form()] = None,
    client_id: Annotated[str | None, Form()] = None,
    client_assertion: Annotated[str | None, Form()] = None,
    client_assertion_type: Annotated[str | None, Form()] = None,
    scope: Annotated[str | None, Form()] = None,
) -> dict:
    return {
        "access_token": config.settings.read_token,
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": scope or "API",
    }
