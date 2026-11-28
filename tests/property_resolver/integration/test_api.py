"""Integration tests for Property Resolver API service.

Tests FastAPI endpoints using FastAPI TestClient (no external network required).
"""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

try:
    from services.property_resolver import geosearch
    from services.property_resolver.app import app
    from services.property_resolver.schemas import PropertyResolution
except ImportError:
    from property_resolver import geosearch
    from property_resolver.app import app
    from property_resolver.schemas import PropertyResolution

client = TestClient(app)


class TestAPIEndpoints:
    """Integration tests for FastAPI routes."""

    def test_health_check_endpoint(self):
        """Test GET /health returns 200 and healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
