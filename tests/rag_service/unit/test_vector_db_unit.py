"""Unit tests for RAG vector database configuration and selection logic."""

import pytest
from src import vector_db


class TestVectorDbSelection:
    """Validate HTTP selection parsing, URL constraints, and security checks."""

    def test_default_embedded_selection_when_no_host(self, monkeypatch):
        monkeypatch.delenv("CHROMA_SERVER_HOST", raising=False)
        monkeypatch.delenv("CHROMA_REQUIRE_HTTP", raising=False)
        assert vector_db._http_selection() is None

