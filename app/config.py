"""Centralized environment-variable configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    read_token: str
    admin_token: str
    gcs_bucket: str
    gcp_project: str
    local_snapshot_path: str
    snapshot_object_name: str = "latest.json"
    archive_prefix: str = "archive/"

    @property
    def has_gcs(self) -> bool:
        return bool(self.gcs_bucket)


def load_settings() -> Settings:
    return Settings(
        read_token=os.environ.get("READ_TOKEN", ""),
        admin_token=os.environ.get("ADMIN_TOKEN", ""),
        gcs_bucket=os.environ.get("GCS_BUCKET", ""),
        gcp_project=os.environ.get("GCP_PROJECT", ""),
        local_snapshot_path=os.environ.get("LOCAL_SNAPSHOT_PATH", ""),
    )


settings = load_settings()


def reload_settings() -> None:
    """Re-read environment variables into ``settings`` (handy for tests)."""
    global settings
    settings = load_settings()
