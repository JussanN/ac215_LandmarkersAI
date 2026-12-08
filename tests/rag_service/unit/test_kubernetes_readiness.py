"""A restored RAG index is Ready only for the pinned release identity."""

import json
import os
from unittest.mock import Mock, patch

import pytest

from src import app


def test_restored_index_identity_controls_readiness(tmp_path):
    root = tmp_path / "restored"
    index = root / "index"
    chroma = index / "chroma"
    chroma.mkdir(parents=True)
    manifest = {
        "status": "complete",
        "collection": "nyc_landmarks",
        "counts": {"total": 2},
        "data_version": "fixture",
        "index_build_id": "build-one",
    }
    (index / "manifest.json").write_text(json.dumps(manifest))
    receipt = {
        "index_build_id": "build-one",
        "manifest": {"uri": "gs://bucket/manifest.json", "generation": 42},
        "snapshot": {"sha256": "a" * 64},
    }
    (root / "restore-receipt.json").write_text(json.dumps(receipt))
    collection = Mock()
    collection.count.return_value = 2
    settings = {
        "LANDMARKERS_DEPLOYMENT": "kubernetes",
        "CHROMA_INDEX_MANIFEST": str(index / "manifest.json"),
        "CHROMA_SERVER_HOST": "",
        "RAG_MANIFEST_URI": "gs://bucket/manifest.json",
        "RAG_MANIFEST_GENERATION": "42",
        "RAG_EXPECTED_INDEX_BUILD_ID": "build-one",
        "RAG_EXPECTED_SNAPSHOT_SHA256": "a" * 64,
    }
    with (
        patch.dict(os.environ, settings),
        patch.object(app, "CHROMA_DB_DIR", chroma),
        patch.object(app, "get_chroma_collection", return_value=collection),
    ):
        assert app.ready_collection()[1]["index_build_id"] == "build-one"
        os.environ["RAG_EXPECTED_SNAPSHOT_SHA256"] = "b" * 64
        with pytest.raises(RuntimeError, match="pinned release"):
            app.ready_collection()
