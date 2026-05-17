"""Thin lazy wrapper around google-cloud-storage."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from . import config

if TYPE_CHECKING:
    from google.cloud.storage import Bucket, Client

logger = logging.getLogger(__name__)

_client: "Client | None" = None


def get_client() -> "Client":
    global _client
    if _client is None:
        from google.cloud.storage import Client as StorageClient

        _client = StorageClient(project=config.settings.gcp_project or None)
    return _client


def get_bucket() -> "Bucket":
    if not config.settings.gcs_bucket:
        raise RuntimeError("GCS_BUCKET environment variable is not set")
    return get_client().bucket(config.settings.gcs_bucket)


def download_text(object_name: str) -> str | None:
    """Download an object as UTF-8 text; return ``None`` if the object is missing."""
    from google.api_core.exceptions import NotFound

    blob = get_bucket().blob(object_name)
    try:
        return blob.download_as_text()
    except NotFound:
        return None


def upload_text(
    object_name: str,
    payload: str,
    content_type: str = "application/json",
) -> None:
    blob = get_bucket().blob(object_name)
    blob.upload_from_string(payload, content_type=content_type)
    logger.info("Uploaded gs://%s/%s (%d bytes)", config.settings.gcs_bucket, object_name, len(payload))
