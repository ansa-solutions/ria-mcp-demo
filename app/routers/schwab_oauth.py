"""Schwab OAuth 2.0 token endpoint mock.

Real path: ``POST https://api.schwabapi.com/v1/oauth/token``
Mock path: ``POST {SERVICE_URL}/schwab/v1/oauth/token``

Accepts any ``grant_type`` + client credentials. Returns the configured
``READ_TOKEN`` as the access token. Wire-compatible with the OAuth client
flow CData / production code paths use.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form

from .. import config

router = APIRouter(prefix="/schwab/v1", tags=["schwab-oauth"])


@router.post("/oauth/token")
async def schwab_token(
    grant_type: Annotated[str | None, Form()] = None,
    code: Annotated[str | None, Form()] = None,
    refresh_token: Annotated[str | None, Form()] = None,
    redirect_uri: Annotated[str | None, Form()] = None,
    client_id: Annotated[str | None, Form()] = None,
    client_secret: Annotated[str | None, Form()] = None,
    scope: Annotated[str | None, Form()] = None,
) -> dict:
    """Issue a Schwab-style OAuth 2.0 access token.

    Accepts ``authorization_code``, ``refresh_token``, and ``client_credentials``
    grants. Any client_id / client_secret is accepted; the mock returns the
    same access token regardless.
    """
    return {
        "access_token": config.settings.read_token,
        "refresh_token": "mock-schwab-refresh-token",
        "token_type": "Bearer",
        "expires_in": 1800,
        "scope": scope or "api",
    }
