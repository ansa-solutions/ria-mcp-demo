"""Admin router — snapshot health, regenerate, and inspection (section 4.6)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends

from .. import datastore as datastore_module
from .. import snapshot_io
from ..auth import require_admin_token
from ..services import generator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@router.get("/health")
async def health() -> dict:
    ds = datastore_module.get()
    last = ds.last_regenerated_at
    age_seconds: float | None = None
    if last is not None:
        age_seconds = (datetime.now(timezone.utc) - last).total_seconds()
    return {
        "status": "ok",
        "lastRegeneratedAt": _iso(last),
        "snapshotAge": age_seconds,
    }


@router.post(
    "/regenerate",
    response_model=generator.RegenSummary,
    dependencies=[Depends(require_admin_token)],
)
async def regenerate(
    seed: int | None = Body(default=None, embed=True,
                            description="Optional seed; defaults to DEFAULT_SEED."),
) -> generator.RegenSummary:
    """Build a fresh world, persist the snapshot, and atomically swap."""
    logger.info("Admin: regenerate requested (seed=%s)", seed)
    summary = generator.regenerate_world(seed=seed, persist=True)
    logger.info("Admin: regenerate complete (%s; %.2fs)",
                summary.counts, summary.durationSeconds)
    return summary


@router.get(
    "/snapshot/latest",
    dependencies=[Depends(require_admin_token)],
)
async def snapshot_latest() -> dict:
    """Return the in-memory datastore as a JSON snapshot (same shape as latest.json)."""
    ds = datastore_module.get()
    return snapshot_io.serialize(ds)
