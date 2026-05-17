"""FastAPI app factory and startup wiring."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import snapshot_io
from .routers import (
    admin,
    emoney,
    emoney_oauth,
    orion,
    orion_security,
    salesforce,
    schwab,
    schwab_oauth,
    servicecloud,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Lifespan startup: loading snapshot into datastore")
    try:
        snapshot_io.load_into_datastore()
    except Exception:
        logger.exception("Snapshot load failed; datastore left empty")
    yield
    logger.info("Lifespan shutdown")


app = FastAPI(
    title="ConnectAI Demo Backend",
    version="0.1.0",
    description=(
        "Synthetic RIA data served through five mock vendor APIs "
        "(Salesforce FSC, Service Cloud, Schwab, eMoney, Orion)."
    ),
    lifespan=lifespan,
)

app.include_router(salesforce.router)
app.include_router(servicecloud.router)
app.include_router(schwab.router)
app.include_router(schwab_oauth.router)
app.include_router(emoney.router)
app.include_router(emoney_oauth.router)
app.include_router(orion.router)
app.include_router(orion_security.router)
app.include_router(admin.router)
