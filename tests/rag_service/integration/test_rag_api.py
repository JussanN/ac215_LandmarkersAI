"""Integration tests for the RAG HTTP handler using a local server."""

import json
from contextlib import closing
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import Mock, patch

from src import app


class TestRagServiceAPI:
    """Integration tests for RagHandler endpoints."""

    @staticmethod
    def _execute_request(method, path):
        """Send one request to the real handler on an available local port."""
        with HTTPServer(("127.0.0.1", 0), app.RagHandler) as server:
            server.timeout = 5
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
                client.request(method, path)
                server.handle_request()
                response = client.getresponse()
                return response.status, json.load(response)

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

    def test_liveness_survives_unavailable_index_but_readiness_fails(self):
        with patch.object(app, "ready_collection", side_effect=RuntimeError("missing index")):
            live_status, _ = self._execute_request("GET", "/livez")
            ready_status, ready_body = self._execute_request("GET", "/readyz")
        assert live_status == 200
        assert ready_status == 503
        assert ready_body == {"error": "RAG_INDEX_UNAVAILABLE"}
