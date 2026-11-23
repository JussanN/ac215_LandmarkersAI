
"""System tests for LandmarkersAI Orchestrator Service.
"""

import os

import pytest
import requests


# -------------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------------

ORCHESTRATOR_BASE_URL = os.environ.get(
    "ORCHESTRATOR_BASE_URL",
    "http://localhost:8002",
).rstrip("/")


# -------------------------------------------------------------------------
# Service availability
# -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def orchestrator_url():
    """Ensure the Orchestrator container is running before testing."""
    try:
        response = requests.get(
            f"{ORCHESTRATOR_BASE_URL}/health",
            timeout=5,
        )
        response.raise_for_status()

        assert response.json().get("service") == "orchestrator"

    except (requests.RequestException, ValueError) as exc:
        pytest.fail(
            f"Orchestrator unavailable at "
            f"{ORCHESTRATOR_BASE_URL}: {exc}"
        )

    return ORCHESTRATOR_BASE_URL


# -------------------------------------------------------------------------
# Local system tests (GitHub Actions)
# -------------------------------------------------------------------------

class TestSystemOrchestrator:
    """System tests against the running Orchestrator HTTP API."""

    def test_live_orchestrator_health(self, orchestrator_url):
        """GET /health returns the expected service status."""
        response = requests.get(
            f"{orchestrator_url}/health",
            timeout=5,
        )

        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "service": "orchestrator",
        }

    def test_live_orchestrator_empty_payload(self, orchestrator_url):
        """POST /analyze rejects an empty request body."""
        response = requests.post(
            f"{orchestrator_url}/analyze",
            json={},
            timeout=5,
        )

        assert response.status_code == 422
        assert "detail" in response.json()

    @pytest.mark.parametrize(
        "payload",
        [
            {
                "address": "",
                "proposed_work": "Replace windows",
            },
            {
                "address": "1 Wall Street",
                "proposed_work": "",
            },
            {
                "address": "1 Wall Street",
            },
            {
                "proposed_work": "Replace windows",
            },
        ],
    )
    def test_live_orchestrator_invalid_payload(
        self,
        orchestrator_url,
        payload,
    ):
        """POST /analyze rejects missing or empty required fields."""
        response = requests.post(
            f"{orchestrator_url}/analyze",
            json=payload,
            timeout=5,
        )

        assert response.status_code == 422
        assert "detail" in response.json()

    def test_live_orchestrator_invalid_route(self, orchestrator_url):
        """Unknown API routes return HTTP 404."""
        response = requests.get(
            f"{orchestrator_url}/nonexistent",
            timeout=5,
        )

        assert response.status_code == 404

    def test_live_orchestrator_invalid_method(self, orchestrator_url):
        """GET /analyze is rejected because only POST is supported."""
        response = requests.get(
            f"{orchestrator_url}/analyze",
            timeout=5,
        )

        assert response.status_code == 405

    def test_live_orchestrator_malformed_json(self, orchestrator_url):
        """POST /analyze rejects malformed JSON."""
        response = requests.post(
            f"{orchestrator_url}/analyze",
            data='{"address":',
            headers={"Content-Type": "application/json"},
            timeout=5,
        )

        assert response.status_code == 422
        assert "detail" in response.json()



# class TestCompletePipeline:
#     """End-to-end tests against live GCP dependencies."""
#
#     def test_live_orchestrator_complete_pipeline(
#         self,
#         orchestrator_url,
#     ):
#         """Test /analyze using all configured downstream services."""
#         payload = {
#             "address": "1 Wall Street, New York, NY",
#             "proposed_work": (
#                 "Replace existing windows with historically "
#                 "appropriate double-hung windows"
#             ),
#             "operating_mode": "BALANCED",
#         }
#
#         response = requests.post(
#             f"{orchestrator_url}/analyze",
#             json=payload,
#             timeout=180,
#         )
#
#         assert response.status_code == 200, response.text
#
#         data = response.json()
#
#         # Verify response structure
#         assert isinstance(data, dict)
#
#         required_fields = (
#             "property",
#             "lookup",
#             "prediction",
#             "retrieved_evidence",
#             "report",
#         )
#
#         for field in required_fields:
#             assert field in data, f"Missing field: {field}"
#
#         assert isinstance(data["property"], dict)
#         assert isinstance(data["lookup"], dict)
#
#         # Verify Vertex AI prediction
#         prediction = data["prediction"]
#
#         assert isinstance(prediction, dict)
#         assert prediction["model_status"] == "VERTEX_AI_ENDPOINT"
#         assert prediction["operating_mode"] == "BALANCED"
#
#         probability = prediction["commission_probability"]
#         assert isinstance(probability, (int, float))
#         assert 0 <= probability <= 1
#
#         assert "predicted_pathway" in prediction
#         assert "threshold" in prediction
#
#         # Verify RAG evidence
#         evidence = data["retrieved_evidence"]
#
#         assert isinstance(evidence, dict)
#         assert "rules" in evidence
#         assert "permits" in evidence
#
#         assert evidence["rules"] is not None
#         assert evidence["permits"] is not None
#
#         # Verify generated report
#         report = data["report"]
#
#         assert isinstance(report, str)
#         assert report.strip()
#
#         assert "RAG service offline" not in report
#         assert not report.startswith("RAG error:")
