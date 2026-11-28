"""Collect offline Chroma probe and server command tests in CI."""

from services.rag_service.tests.test_chroma_http_server import (
    test_accepts_native_rust_api_version_without_mislabeling_package_version,
    test_count_detects_duplicate_paged_identifiers,
    test_http_check_rejects_incomplete_or_incompatible_server,
    test_http_check_requires_counts_dimension_and_both_known_retrievals,
    test_invalid_port_never_launches_server,
    test_real_server_command_uses_selected_directory_and_port,
)

__all__ = [
    "test_accepts_native_rust_api_version_without_mislabeling_package_version",
    "test_count_detects_duplicate_paged_identifiers",
    "test_http_check_rejects_incomplete_or_incompatible_server",
    "test_http_check_requires_counts_dimension_and_both_known_retrievals",
    "test_invalid_port_never_launches_server",
    "test_real_server_command_uses_selected_directory_and_port",
]
