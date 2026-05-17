"""Snapshot serialization and GCS (or local-file) persistence.

The on-disk snapshot is a single JSON document keyed by entity-collection name.
Loading hydrates the in-memory datastore; saving serializes the datastore and
uploads both ``latest.json`` and a timestamped ``archive/`` object atomically.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import datastore
from . import config

logger = logging.getLogger(__name__)


def _archive_object_name(now: datetime) -> str:
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{config.settings.archive_prefix}snapshot-{stamp}.json"


def _parse_regenerated_at(raw: Any) -> datetime | None:
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw
    text = str(raw).replace("Z", "+00:00")
    return datetime.fromisoformat(text)


def hydrate(payload: dict, target: datastore.Datastore) -> None:
    """Populate a Datastore from a parsed snapshot dict."""
    target.version = payload.get("version", 3)
    target.seed = payload.get("seed")
    target.last_regenerated_at = _parse_regenerated_at(payload.get("regeneratedAt"))
    target.households = payload.get("households", {}) or {}
    target.clients = payload.get("clients", {}) or {}
    target.advisors = payload.get("advisors", {}) or {}
    target.accounts = payload.get("accounts", {}) or {}
    target.holdings = payload.get("holdings", {}) or {}
    target.daily_balances = payload.get("dailyBalances", {}) or {}
    target.transactions = payload.get("transactions", {}) or {}
    target.plans = payload.get("plans", {}) or {}
    target.cases = payload.get("cases", {}) or {}
    target.case_comments = payload.get("caseComments", {}) or {}
    target.goals = payload.get("goals", {}) or {}
    target.discrepancies = payload.get("discrepancies", []) or []
    target.reporting_cache = payload.get("reportingCache", {}) or {}
    target.analytics_cache = payload.get("analyticsCache", {}) or {}
    target.rebuild_indices()


def serialize(ds: datastore.Datastore) -> dict:
    """Convert a Datastore into a plain-dict snapshot suitable for JSON."""
    regen = ds.last_regenerated_at
    return {
        "version": ds.version,
        "seed": ds.seed,
        "regeneratedAt": (
            regen.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            if regen
            else None
        ),
        "households": ds.households,
        "clients": ds.clients,
        "advisors": ds.advisors,
        "accounts": ds.accounts,
        "holdings": ds.holdings,
        "dailyBalances": ds.daily_balances,
        "transactions": ds.transactions,
        "plans": ds.plans,
        "cases": ds.cases,
        "caseComments": ds.case_comments,
        "goals": ds.goals,
        "discrepancies": ds.discrepancies,
        "reportingCache": ds.reporting_cache,
        "analyticsCache": ds.analytics_cache,
    }


def _load_text() -> str | None:
    if config.settings.has_gcs:
        try:
            from . import gcs_client

            return gcs_client.download_text(config.settings.snapshot_object_name)
        except Exception:
            logger.exception("Failed to read snapshot from gs://%s/%s",
                             config.settings.gcs_bucket, config.settings.snapshot_object_name)
            return None
    if config.settings.local_snapshot_path:
        path = Path(config.settings.local_snapshot_path)
        if path.exists():
            return path.read_text(encoding="utf-8")
        logger.info("Local snapshot file %s not found", path)
    return None


def load_into_datastore() -> None:
    """Load the latest snapshot into the singleton datastore.

    Gracefully handles a missing snapshot: leaves the datastore empty and
    ``last_regenerated_at = None``.
    """
    ds = datastore.get()
    payload_text = _load_text()
    if not payload_text:
        logger.info("No snapshot found; datastore starts empty")
        return
    payload = json.loads(payload_text)
    hydrate(payload, ds)
    logger.info(
        "Hydrated datastore: %d households, %d clients, %d accounts, regeneratedAt=%s",
        len(ds.households),
        len(ds.clients),
        len(ds.accounts),
        ds.last_regenerated_at,
    )


def write_snapshot(ds: datastore.Datastore) -> tuple[str, str | None]:
    """Serialize and persist the snapshot.

    Returns ``(latest_pointer, archive_pointer)``. ``archive_pointer`` is
    ``None`` for local-file persistence.
    """
    payload = serialize(ds)
    body = json.dumps(payload, default=str, separators=(",", ":"))
    now = ds.last_regenerated_at or datetime.now(timezone.utc)
    archive_name = _archive_object_name(now)

    if config.settings.has_gcs:
        from . import gcs_client

        gcs_client.upload_text(config.settings.snapshot_object_name, body)
        gcs_client.upload_text(archive_name, body)
        return (
            f"gs://{config.settings.gcs_bucket}/{config.settings.snapshot_object_name}",
            f"gs://{config.settings.gcs_bucket}/{archive_name}",
        )

    if config.settings.local_snapshot_path:
        path = Path(config.settings.local_snapshot_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        return (str(path), None)

    raise RuntimeError(
        "No snapshot destination configured (set GCS_BUCKET or LOCAL_SNAPSHOT_PATH)"
    )
