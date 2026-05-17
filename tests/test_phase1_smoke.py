"""Phase 1 smoke tests: app boots, health works, auth-protected routes 401."""

from __future__ import annotations

import os

os.environ.setdefault("READ_TOKEN", "test-read-token")
os.environ.setdefault("ADMIN_TOKEN", "test-admin-token")

from fastapi.testclient import TestClient

# Re-import after env vars are set so config.settings picks them up.
import importlib

from app import config as app_config

app_config.settings = app_config.load_settings()

from app.main import app  # noqa: E402

import app.auth as app_auth  # noqa: E402

importlib.reload(app_auth)


client = TestClient(app)


def test_health_returns_ok_with_null_when_empty():
    # Reset the singleton to empty so this assertion is robust to test ordering.
    from app import datastore as datastore_module
    from app.datastore import Datastore

    datastore_module.swap(Datastore())

    r = client.get("/admin/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["lastRegeneratedAt"] is None
    assert body["snapshotAge"] is None


def test_auth_dependencies_reject_missing_and_wrong_tokens():
    """Auth dependencies fire on registered routes — verified end-to-end in Phase 4.

    For Phase 1, call the dependency callables directly to confirm they raise
    401 on missing / wrong tokens.
    """
    import asyncio

    from fastapi import HTTPException

    from app.auth import require_admin_token, require_read_token

    async def _expect_401(dep, header):
        try:
            await dep(authorization=header)
        except HTTPException as exc:
            assert exc.status_code == 401
            return
        raise AssertionError("expected HTTPException(401)")

    asyncio.run(_expect_401(require_read_token, None))
    asyncio.run(_expect_401(require_read_token, "Bearer wrong"))
    asyncio.run(_expect_401(require_admin_token, None))
    asyncio.run(_expect_401(require_admin_token, "Bearer wrong"))


def test_auth_dependencies_accept_correct_tokens():
    import asyncio

    from app.auth import require_admin_token, require_read_token

    asyncio.run(require_read_token(authorization="Bearer test-read-token"))
    asyncio.run(require_admin_token(authorization="Bearer test-admin-token"))


def test_openapi_json_published():
    r = client.get("/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    assert spec["info"]["title"] == "ConnectAI Demo Backend"
    # Six router prefixes should be discoverable in paths even with no routes yet.
    # Only /admin/health exists in Phase 1, but the routers are mounted.
    assert "/admin/health" in spec["paths"]
