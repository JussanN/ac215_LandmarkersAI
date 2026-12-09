"""Integration tests for Orchestrator FastAPI endpoints using TestClient."""

from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
from services.orchestrator.app import app

client = TestClient(app)


class TestOrchestratorAPI:
    """Integration tests for Orchestrator routes."""

    def test_health_check_endpoint(self):
        """GET /health returns 200 and orchestrator status."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "orchestrator"}

    def test_analyze_empty_payload_rejected(self):
        """POST /analyze with empty body returns 422 or 400 validation error."""
        response = client.post("/analyze", json={})
        assert response.status_code in (400, 422)

    def test_analyze_with_mocked_pipeline(self):
        """POST /analyze executes orchestration pipeline and returns aggregated report."""
        mock_result = {
            "property": {"input_address": "420 W 20th St", "bbl": "1007177504"},
            "lookup": {"in_historic_district": True},
            "prediction": {
                "commission_probability": 0.12,
                "predicted_pathway": "STAFF",
                "operating_mode": "BALANCED",
                "model_status": "MOCKED",
            },
            "retrieved_evidence": {
                "rules": "Mocked LPC Rule 63",
                "permits": "Mocked Historical Permit",
            },
            "report": "Comprehensive Compliance Summary: Staff review recommended.",
        }

        with patch("services.orchestrator.app.execute_pipeline", return_value=mock_result) as mock_pipe:
            response = client.post(
                "/analyze",
                json={
                    "address": "420 West 20th Street, New York, NY",
                    "proposed_work": "Replace deteriorated windows",
                    "operating_mode": "BALANCED",
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["prediction"]["predicted_pathway"] == "STAFF"
        assert "Comprehensive Compliance Summary" in data["report"]
        mock_pipe.assert_called_once()

    def test_analyze_preserves_typed_dependency_error(self):
        with patch(
            "services.orchestrator.app.execute_pipeline",
            side_effect=HTTPException(status_code=404, detail="Address not found"),
        ):
            response = client.post(
                "/analyze", json={"address": "Unknown address", "proposed_work": "Replace windows"}
            )

        assert response.status_code == 404
        assert response.json() == {"detail": "Address not found"}

    def test_analyze_converts_unhandled_pipeline_error_to_http_500(self):
        with patch(
            "services.orchestrator.app.execute_pipeline", side_effect=RuntimeError("Model unavailable")
        ):
            response = client.post(
                "/analyze", json={"address": "17 King Street", "proposed_work": "Replace windows"}
            )

        assert response.status_code == 500
        assert response.json() == {"detail": "Model unavailable"}
