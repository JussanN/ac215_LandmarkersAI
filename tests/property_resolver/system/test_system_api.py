"""System tests for LandmarkersAI API Service.

Tests the live running API server over HTTP as a black box.
Requires the container to be running at localhost:8080.
"""

import time
import pytest
import requests

API_BASE_URL = "http://localhost:8080"


def is_api_running():
    """Check if the live API server is accessible on localhost:8080."""
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=2)
        return response.status_code == 200
    except Exception:
        return False


@pytest.mark.skipif(not is_api_running(), reason="API server is not running at localhost:8080")
class TestSystemAPI:
    """System tests against the live API server."""

    def test_live_health_endpoint(self):
        """Test the live /health endpoint responds with 200 and ok status."""
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        assert response.status_code == 200
        data = response.json()
        assert data == {"status": "ok"}
        assert "application/json" in response.headers.get("content-type", "")


