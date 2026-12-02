"""Kubernetes readiness must reject a missing or mismatched classifier schema."""

import hashlib
import json

from fastapi.testclient import TestClient

from services.orchestrator import app as service


def test_kubernetes_routes_cannot_target_legacy_cloud_run():
    assert service.internal_service_url("http://property-resolver:8000/resolve", "/resolve")
    assert not service.internal_service_url(
        "https://property-resolver-service-ms3-507335899324.us-central1.run.app/resolve", "/resolve"
    )


def test_kubernetes_readiness_requires_selected_schema(tmp_path, monkeypatch):
    schema = {
        "schema_version": "1.0.0",
        "work_token_column": "feature_work_tokens",
        "categorical_features": ["borough"],
        "work_tokens": ["repair"],
        "model_features": ["feature_work_tokens_repair"],
        "required_inputs": ["feature_work_tokens", "borough"],
    }
    content = json.dumps(schema).encode()
    path = tmp_path / "schema.json"
    path.write_bytes(content)
    monkeypatch.setattr(service, "KUBERNETES", True)
    monkeypatch.setenv("LANDMARKERS_CLASSIFIER_SCHEMA", str(path))
    monkeypatch.setenv("LANDMARKERS_CLASSIFIER_SCHEMA_SHA256", hashlib.sha256(content).hexdigest())
    client = TestClient(service.app)

    assert client.get("/livez").status_code == 200
    assert client.get("/readyz").status_code == 200

    path.write_bytes(content + b" ")
    assert client.get("/readyz").status_code == 503
    path.unlink()
    assert client.get("/readyz").status_code == 503
