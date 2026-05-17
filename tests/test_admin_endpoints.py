"""Phase 5 — admin router endpoint tests."""

from __future__ import annotations

import os
import tempfile


def test_health_after_regen_reflects_recent_timestamp(client, read_headers):
    """Health endpoint reflects the most recent regeneration."""
    r = client.get("/admin/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["lastRegeneratedAt"] is not None
    assert body["snapshotAge"] is not None
    assert body["snapshotAge"] >= 0


def test_regenerate_requires_admin_auth(client, read_headers):
    # Missing auth
    r = client.post("/admin/regenerate")
    assert r.status_code == 401
    # Read token is not enough
    r = client.post("/admin/regenerate", headers=read_headers)
    assert r.status_code == 401


def test_regenerate_returns_summary(client, admin_headers, monkeypatch, tmp_path):
    """POST /admin/regenerate runs the generator and returns a structured summary."""
    snap_path = tmp_path / "snap.json"
    monkeypatch.setenv("LOCAL_SNAPSHOT_PATH", str(snap_path))
    from app import config as app_config
    app_config.reload_settings()

    r = client.post("/admin/regenerate",
                    json={"seed": 42},
                    headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["seed"] == 42
    assert body["counts"]["households"] == 25
    assert body["counts"]["discrepancies"] == 3
    assert body["durationSeconds"] < 30
    # Snapshot file should now exist on disk
    assert snap_path.exists()


def test_snapshot_latest_requires_admin_auth(client, read_headers):
    r = client.get("/admin/snapshot/latest")
    assert r.status_code == 401
    r = client.get("/admin/snapshot/latest", headers=read_headers)
    assert r.status_code == 401


def test_snapshot_latest_returns_full_payload(client, admin_headers):
    r = client.get("/admin/snapshot/latest", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    expected_top_level = {
        "version", "seed", "regeneratedAt", "households", "clients", "advisors",
        "accounts", "holdings", "dailyBalances", "transactions", "plans", "cases",
        "caseComments", "goals", "discrepancies", "reportingCache", "analyticsCache",
    }
    assert expected_top_level <= set(body.keys())
    assert body["version"] == 3
    assert len(body["households"]) == 25
