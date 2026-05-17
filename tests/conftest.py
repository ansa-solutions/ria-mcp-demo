"""Shared test fixtures.

conftest.py is loaded by pytest before any test modules, so setting env
vars here means ``app.config.settings`` picks them up at first import.
"""

from __future__ import annotations

import os

os.environ.setdefault("READ_TOKEN", "test-read-token")
os.environ.setdefault("ADMIN_TOKEN", "test-admin-token")

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import generator


@pytest.fixture(scope="session")
def regen_once():
    """Run the generator once per session and return its summary."""
    return generator.regenerate_world(seed=42, persist=False)


@pytest.fixture(scope="session")
def client(regen_once) -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="session")
def read_headers() -> dict[str, str]:
    """Salesforce FSC / Service Cloud / Schwab — Authorization: Bearer."""
    return {"Authorization": "Bearer test-read-token"}


@pytest.fixture(scope="session")
def admin_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-admin-token"}


@pytest.fixture(scope="session")
def emoney_headers() -> dict[str, str]:
    """eMoney requires both Authorization: Bearer and API-Key headers."""
    return {
        "Authorization": "Bearer test-read-token",
        "API-Key": "mock-emoney-api-key",
    }


@pytest.fixture(scope="session")
def orion_headers() -> dict[str, str]:
    """Orion uses Authorization: Session — NOT Bearer."""
    return {"Authorization": "Session test-read-token"}
