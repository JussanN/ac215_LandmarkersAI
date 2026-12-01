from unittest.mock import Mock

import pytest

from services.orchestrator import app as gateway


def test_private_classifier_receives_requested_mode_and_returns_warning(monkeypatch):
    monkeypatch.setenv("CLASSIFIER_URL", "http://classifier:8080/predict")
    inputs = {"feature_work_tokens": "actions_replace; facade_locations_front_facade"}
    result = {
        "operating_mode": "HIGH_RECALL", "front_facade_omitted": True,
        "model_version": "release-123", "commission_probability": 0.34,
    }
    response = Mock()
    response.json.return_value = {"predictions": [result]}
    post = Mock(return_value=response)
    monkeypatch.setattr(gateway.requests, "post", post)
    assert gateway.score_proposal(inputs, "HIGH_RECALL") == (result, "GKE_CLASSIFIER", True)
    post.assert_called_once_with(
        "http://classifier:8080/predict",
        json={"instances": [inputs], "parameters": {"operating_mode": "HIGH_RECALL"}},
        timeout=(3, 30),
    )
    response.raise_for_status.assert_called_once()


def test_rejects_mismatched_operating_mode(monkeypatch):
    monkeypatch.setenv("CLASSIFIER_URL", "http://classifier:8080/predict")
    response = Mock()
    response.json.return_value = {"predictions": [{"operating_mode": "BALANCED"}]}
    monkeypatch.setattr(gateway.requests, "post", Mock(return_value=response))
    with pytest.raises(ValueError, match="operating mode"):
        gateway.score_proposal({}, "HIGH_PRECISION")
