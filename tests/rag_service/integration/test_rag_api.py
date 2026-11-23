"""Integration tests for RAG Service HTTP Handler.

Tests the HTTP request lifecycle, route handling, input validation,
retrieval integration, and response contracts using a mock HTTP harness.
"""

import io
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src import app


class TestRagServiceAPI:
    """Integration tests for RagHandler endpoints."""

    def test_health_check_healthy(self):
        """GET /health returns 200 and collection status when index is available."""
        mock_collection = Mock()
        mock_collection.count.return_value = 21127
        mock_state = {"status": "ok", "service": "rag_service", "collection": "nyc_landmarks", "count": 21127}

        with patch.object(app, "ready_collection", return_value=(mock_collection, mock_state)):
            status, data = self._execute_request("GET", "/health")

        assert status == 200
        assert data["status"] == "ok"
        assert data["service"] == "rag_service"
