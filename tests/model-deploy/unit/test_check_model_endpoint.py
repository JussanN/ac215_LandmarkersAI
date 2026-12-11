"""Offline checks for the post-deployment Vertex endpoint probe."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("check_model_endpoint", ROOT / "scripts/check_model_endpoint.py")
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)
ENDPOINT = "projects/demo/locations/us-central1/endpoints/123"
MODEL = "projects/demo/locations/us-central1/models/456"


def fixtures():
    endpoint = {
        "name": ENDPOINT,
        "deployedModels": [{"id": "789", "model": MODEL, "modelVersionId": "2"}],
        "trafficSplit": {"789": 100},
    }
    prediction = {
        "deployedModelId": "789",
        "predictions": [
            {
                "commission_probability": 0.6,
                "threshold": 0.5,
                "predicted_pathway": "COMMISSION_RISK",
                "operating_mode": "BALANCED",
                "model_version": "test-v1",
                "feature_schema_version": "schema-v1",
            }
        ],
    }
    model = {
        "name": MODEL,
        "versionId": "2",
        "containerSpec": {"imageUri": "us-central1-docker.pkg.dev/demo/repo/serving:v2"},
        "artifactUri": "gs://demo-bucket/models/v2/",
    }
    return endpoint, prediction, model


def run_check(tmp_path, capsys, responses):
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"instances": [{"model_inputs": {}}], "parameters": {"operating_mode": "BALANCED"}}))
    output = tmp_path / "evidence.json"
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout=json.dumps(responses[len(calls) - 1]), stderr="")

    with patch.object(CHECKER.subprocess, "run", side_effect=fake_run):
        status = CHECKER.main(
            [
                "--project",
                "demo",
                "--region",
                "us-central1",
                "--endpoint-id",
                "123",
                "--request",
                str(request),
                "--output",
                str(output),
            ]
        )
    return status, calls, output, capsys.readouterr()


def test_success_records_served_model_image_and_artifact(tmp_path, capsys):
    status, calls, output, captured = run_check(tmp_path, capsys, fixtures())

    assert status == 0, captured.err
    assert [call[1:4] for call in calls] == [
        ["ai", "endpoints", "describe"],
        ["ai", "endpoints", "predict"],
        ["ai", "models", "describe"],
    ]
    assert "456@2" in calls[2]
    evidence = json.loads(output.read_text())
    assert evidence["endpoint"] == ENDPOINT
    assert evidence["deployed_model_id"] == "789"
    assert evidence["traffic_percent"] == 100
    assert evidence["image_uri"] == "us-central1-docker.pkg.dev/demo/repo/serving:v2"
    assert evidence["model_artifact_uri"] == "gs://demo-bucket/models/v2/"
    assert evidence["prediction_count"] == 1
    assert json.loads(captured.out) == evidence


def test_accepts_canonical_numeric_project_resource_names(tmp_path, capsys):
    endpoint, prediction, model = fixtures()
    endpoint["name"] = endpoint["name"].replace("projects/demo/", "projects/123456789/")
    endpoint["deployedModels"][0]["model"] = endpoint["deployedModels"][0]["model"].replace(
        "projects/demo/", "projects/123456789/"
    )
    model["name"] = model["name"].replace("projects/demo/", "projects/123456789/") + "@2"

    status, _, output, captured = run_check(tmp_path, capsys, (endpoint, prediction, model))

    assert status == 0, captured.err
    assert json.loads(output.read_text())["endpoint"] == ENDPOINT


def test_no_traffic_fails_before_prediction(tmp_path, capsys):
    endpoint, prediction, model = fixtures()
    endpoint["trafficSplit"] = {"789": 0}

    status, calls, output, captured = run_check(tmp_path, capsys, (endpoint, prediction, model))

    assert status == 1
    assert len(calls) == 1
    assert not output.exists()
    assert "no ready deployed model" in captured.err


def test_invalid_prediction_fails_before_model_lookup(tmp_path, capsys):
    endpoint, prediction, model = fixtures()
    prediction["predictions"][0]["commission_probability"] = 1.5

    status, calls, output, captured = run_check(tmp_path, capsys, (endpoint, prediction, model))

    assert status == 1
    assert len(calls) == 2
    assert not output.exists()
    assert "commission_probability" in captured.err


def test_registry_mismatch_fails_without_evidence(tmp_path, capsys):
    endpoint, prediction, model = fixtures()
    model["versionId"] = "3"

    status, _, output, captured = run_check(tmp_path, capsys, (endpoint, prediction, model))

    assert status == 1
    assert not output.exists()
    assert "version does not match" in captured.err
