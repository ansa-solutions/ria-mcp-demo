"""Runtime guards against import-time and runtime-name errors.

The Cloud Run NameError we hit on 2026-05-12 (``config`` undefined inside
``gcs_client.get_bucket``) slipped past the existing test suite because the
test runner uses ``LOCAL_SNAPSHOT_PATH``, so ``gcs_client`` is never invoked.

This file is the safety net:

1. ``test_all_app_modules_import_clean`` walks the ``app`` package and
   ``import`` s every submodule. Catches top-level syntax / import errors.
2. The ``gcs_client`` and ``snapshot_io`` tests below ACTUALLY CALL the GCS
   write path with the upstream google client mocked. Catches NameErrors and
   attribute-resolution bugs inside function bodies — which a plain import
   cannot detect.
"""

from __future__ import annotations

import importlib
import pkgutil
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

import app
from app import config, gcs_client


def test_all_app_modules_import_clean():
    """Every submodule of ``app`` must import without error."""
    failures: list[tuple[str, BaseException]] = []
    for modinfo in pkgutil.walk_packages(app.__path__, prefix="app."):
        try:
            importlib.import_module(modinfo.name)
        except BaseException as e:  # noqa: BLE001 — diagnostic
            failures.append((modinfo.name, e))
    assert not failures, "Module import failures: " + "; ".join(
        f"{name}: {type(err).__name__}: {err}" for name, err in failures
    )


@pytest.fixture
def gcs_mocked(monkeypatch):
    """Configure settings + replace google-cloud-storage with a Mock chain."""
    monkeypatch.setenv("GCS_BUCKET", "test-bucket")
    monkeypatch.setenv("GCP_PROJECT", "test-project")
    config.reload_settings()

    mock_blob = MagicMock(name="blob")
    mock_bucket = MagicMock(name="bucket")
    mock_bucket.blob.return_value = mock_blob
    mock_client = MagicMock(name="storage.Client")
    mock_client.bucket.return_value = mock_bucket

    # Reset the lazy cache and stub get_client so we don't touch real GCS.
    monkeypatch.setattr(gcs_client, "_client", None)
    monkeypatch.setattr(gcs_client, "get_client", lambda: mock_client)

    yield mock_client, mock_bucket, mock_blob

    # Restore settings to whatever conftest set up.
    monkeypatch.delenv("GCS_BUCKET", raising=False)
    monkeypatch.delenv("GCP_PROJECT", raising=False)
    config.reload_settings()


def test_gcs_get_bucket_raises_clear_error_when_unset(monkeypatch):
    """No GCS_BUCKET set → RuntimeError with helpful message (no NameError)."""
    monkeypatch.delenv("GCS_BUCKET", raising=False)
    config.reload_settings()
    with pytest.raises(RuntimeError, match="GCS_BUCKET"):
        gcs_client.get_bucket()
    config.reload_settings()  # restore for the rest of the session


def test_gcs_upload_text_invokes_blob_upload(gcs_mocked):
    """upload_text() resolves every name inside its body (regression: config NameError)."""
    _client, bucket, blob = gcs_mocked
    gcs_client.upload_text("latest.json", '{"hello": "world"}')
    bucket.blob.assert_called_with("latest.json")
    blob.upload_from_string.assert_called_once_with(
        '{"hello": "world"}', content_type="application/json"
    )


def test_gcs_download_text_returns_payload_when_present(gcs_mocked):
    _, _, blob = gcs_mocked
    blob.download_as_text.return_value = '{"ok": true}'
    assert gcs_client.download_text("latest.json") == '{"ok": true}'


def test_gcs_download_text_returns_none_on_not_found(gcs_mocked):
    from google.api_core.exceptions import NotFound

    _, _, blob = gcs_mocked
    blob.download_as_text.side_effect = NotFound("missing")
    assert gcs_client.download_text("missing.json") is None


def test_snapshot_io_write_to_gcs_executes_clean(gcs_mocked):
    """End-to-end repro for the Cloud Run /admin/regenerate 500: this test
    exercises the exact line ``gcs_client.upload_text(config.settings.snapshot_object_name, ...)``
    that crashed in production before the fix.
    """
    _, _, blob = gcs_mocked
    from app import snapshot_io
    from app.datastore import Datastore

    ds = Datastore()
    ds.last_regenerated_at = datetime.now(timezone.utc)

    latest, archive = snapshot_io.write_snapshot(ds)
    assert latest == "gs://test-bucket/latest.json"
    assert archive is not None and archive.startswith("gs://test-bucket/archive/")
    # Two uploads: latest.json + archive/snapshot-…json
    assert blob.upload_from_string.call_count == 2
