"""Unit tests for Orchestrator service schemas, validation, and mocked orchestration."""

import sys
from unittest.mock import MagicMock, Mock, patch
import pytest

# Ensure google cloud modules can be resolved even in minimal test environments
if "google.cloud.aiplatform" not in sys.modules:
    try:
        import google.cloud.aiplatform  # noqa: F401
    except ImportError:
        mock_google = MagicMock()
        for mod in [
            "google",
            "google.auth",
            "google.auth.transport",
            "google.auth.transport.requests",
            "google.oauth2",
            "google.oauth2.id_token",
            "google.cloud",
            "google.cloud.aiplatform",
            "google.cloud.storage",
        ]:
            sys.modules[mod] = mock_google

from pydantic import ValidationError
from services.orchestrator.app import AnalyzeRequest, execute_pipeline, health


class TestOrchestratorUnit:
    """Unit tests for Orchestrator request models and helper contracts."""

    def test_health_helper(self):
        result = health()
        assert result == {"status": "ok", "service": "orchestrator"}

    def test_valid_analyze_request(self):
        req = AnalyzeRequest(
            address="420 West 20th Street, New York, NY",
            proposed_work="Replace historic wood windows on facade",
            operating_mode="BALANCED",
        )
        assert req.address == "420 West 20th Street, New York, NY"
        assert req.proposed_work == "Replace historic wood windows on facade"
        assert req.operating_mode == "BALANCED"

    def test_empty_address_rejected(self):
        with pytest.raises(ValidationError):
            AnalyzeRequest(address="", proposed_work="Replace windows")

    def test_empty_proposed_work_rejected(self):
        with pytest.raises(ValidationError):
            AnalyzeRequest(address="420 West 20th Street", proposed_work="")

    @patch("services.orchestrator.app.get_id_token", return_value="mock-token")
    @patch("services.orchestrator.app.requests.post")
    @patch("services.orchestrator.app.prepare_proposal")
    @patch("services.orchestrator.app.get_vertex_endpoint")
    def test_basic_mocked_orchestration_and_vertex_prediction(
        self, mock_endpoint_fn, mock_prepare, mock_post, mock_token
    ):
        """Test complete orchestration flow with mocked downstream microservices and Vertex AI."""
        # 1. Mock Property Resolver response
        mock_prop_resp = Mock()
        mock_prop_resp.ok = True
        mock_prop_resp.status_code = 200
        mock_prop_resp.json.return_value = {
            "input_address": "420 West 20th Street, New York, NY",
            "normalized_address": "420 WEST 20 STREET",
            "borough": "MANHATTAN",
            "block": "717",
            "lot": "7504",
            "bbl": "1007177504",
            "status": "resolved",
        }

        # 2. Mock RAG response
        mock_rag_resp = Mock()
        mock_rag_resp.ok = True
        mock_rag_resp.json.return_value = {
            "retrieved_rules": "Rule 63: Windows",
            "retrieved_permits": "Permit 123",
            "report": "Staff review pathway recommended.",
        }
        mock_post.side_effect = [mock_prop_resp, mock_rag_resp]

        # 3. Mock proposal preparation
        mock_prepare.return_value = {
            "property": {"address": "420 West 20th Street"},
            "lookup": {"designation_types": ["Historic District"]},
            "model_inputs": {"bbl": "1007177504", "work_type": "windows"},
        }

        # 4. Mock Vertex AI Prediction
        mock_endpoint = Mock()
        mock_pred_response = Mock()
        mock_pred_response.predictions = [
            {
                "commission_probability": 0.12,
                "predicted_pathway": "STAFF",
                "threshold": 0.5,
            }
        ]
        mock_endpoint.predict.return_value = mock_pred_response
        mock_endpoint_fn.return_value = mock_endpoint

        # Execute orchestration pipeline
        result = execute_pipeline(
            address="420 West 20th Street, New York, NY",
            proposed_work="Replace facade windows",
            operating_mode="BALANCED",
        )

        assert result["prediction"]["predicted_pathway"] == "STAFF"
        assert result["prediction"]["commission_probability"] == 0.12
        assert result["prediction"]["model_status"] == "VERTEX_AI_ENDPOINT"
        assert "Staff review pathway" in result["report"]
        mock_endpoint.predict.assert_called_once()
