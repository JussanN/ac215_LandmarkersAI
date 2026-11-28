"""Exercise Chroma preparation and verification with local test files."""

import sys
from unittest.mock import Mock

import pytest

from services.rag_service.tests.test_chroma_http_server import (
    test_output_is_a_small_complete_json_record,
    test_rejects_incompatible_producer_metadata,
    test_rejects_linked_database_and_linked_restore_root,
    test_rejects_wrong_or_partial_existing_receipt_without_overwrite,
    test_require_prepared_does_not_create_missing_directory,
    test_restore_new_directory_once_with_exact_pins,
    test_reuses_matching_preparation_without_any_database_or_cloud_client,
)
from src import chroma_http_check, vector_db

__all__ = [
    "test_output_is_a_small_complete_json_record",
    "test_rejects_incompatible_producer_metadata",
    "test_rejects_linked_database_and_linked_restore_root",
    "test_rejects_wrong_or_partial_existing_receipt_without_overwrite",
    "test_require_prepared_does_not_create_missing_directory",
    "test_restore_new_directory_once_with_exact_pins",
    "test_reuses_matching_preparation_without_any_database_or_cloud_client",
]


def test_failed_probe_closes_client_and_writes_no_file(tmp_path, monkeypatch):
    output = tmp_path / "evidence.json"
    client = Mock()
    client.heartbeat.return_value = 0
    monkeypatch.setattr(vector_db, "get_chroma_client", lambda: client)
    monkeypatch.setenv("CHROMA_REQUIRE_HTTP", "0")
    argv = ["chroma_http_check", "--output", str(output)]
    monkeypatch.setattr(sys, "argv", argv)

    with pytest.raises(RuntimeError, match="heartbeat"):
        chroma_http_check.main()

    client.close.assert_called_once_with()
    assert not output.exists()
