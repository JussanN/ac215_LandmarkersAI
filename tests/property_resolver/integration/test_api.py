"""Integration tests for Property Resolver API service.

Tests FastAPI endpoints using FastAPI TestClient (no external network required).
"""

from fastapi.testclient import TestClient

try:
    from services.property_resolver.app import app
except ImportError:
    from property_resolver.app import app

client = TestClient(app)


class TestAPIEndpoints:
    """Integration tests for FastAPI routes."""

    def test_health_check_endpoint(self):
        """Test GET /health returns 200 and healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
