"""Exercise the real HTTP server with a disposable, generated model bundle.

The tracked artifacts/models/lpc_pathway/prototype-2025-v1 bundle and
model-deploy/request.json are inputs for the separate container smoke test.
That prototype is not a substitute for the artifact selected for a Vertex
deployment.
"""

import importlib.util
import json
import math
import os
import pickle
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest
from catboost import CatBoostClassifier
from google.cloud import storage

from modeling.calibration import ProbabilityCalibrator
from modeling.model_features import ModelFeatureTransformer

ROOT = Path(__file__).resolve().parents[3]
SERVER_PATH = ROOT / "model-deploy" / "model_server.py"
GCS_FIXTURE_URI = "gs://fixture-models/pathway/run-1/"
GCS_FIXTURE_PREFIX = "pathway/run-1/"
BUNDLE_FILES = ("model.cbm", "calibrator.pkl", "feature_schema.json", "model_metadata.json", "thresholds.json")
CATEGORICAL = [
    "feature_borough",
    "feature_borough_block",
    "feature_is_individual_landmark",
    "feature_is_historic_district",
    "feature_is_scenic_landmark",
]


def operating_mode(name, threshold):
    """Supply the policy metadata required by PathwayPredictor."""
    return {
        "name": name,
        "threshold": threshold,
        "validation_period": "2024",
        "commission_recall": 0.65,
        "commission_precision": 0.20,
        "flag_rate": 0.10,
        "definition": f"Test policy for {name}.",
        "selection_rationale": "Integration test fixture.",
    }


@pytest.fixture
def model_bundle(tmp_path):
    """Train and save a tiny deterministic bundle without external artifacts."""
    rows = []
    for index in range(8):
        borough = "MANHATTAN" if index < 4 else "BROOKLYN"
        rows.append(
            {
                "review_type": "COMMISSION" if index in {2, 5, 7} else "STAFF",
                "feature_work_tokens": "work_interior" if index % 2 == 0 else "work_signage",
                "feature_borough": borough,
                "feature_borough_block": f"{borough}:{index + 1}",
                "feature_is_individual_landmark": "True" if index % 2 else "False",
                "feature_is_historic_district": "False" if index % 2 else "True",
                "feature_is_scenic_landmark": "False",
            }
        )
    frame = pd.DataFrame(rows)
    transformer = ModelFeatureTransformer.from_training_data(
        frame,
        CATEGORICAL,
        "feature_work_tokens",
        CATEGORICAL + ["work_interior", "work_signage"],
        "test-schema",
    )
    features = transformer.transform_frame(frame)
    target = frame["review_type"].eq("COMMISSION").astype(int)
    model = CatBoostClassifier(iterations=12, depth=2, random_seed=42, verbose=False, allow_writing_files=False)
    model.fit(features, target, cat_features=CATEGORICAL)
    calibrator = ProbabilityCalibrator("raw").fit(
        model.predict_proba(features)[:, 1], target, source_split="validation"
    )

    model.save_model(str(tmp_path / "model.cbm"))
    with (tmp_path / "calibrator.pkl").open("wb") as file:
        pickle.dump(calibrator, file)
    (tmp_path / "feature_schema.json").write_text(json.dumps(transformer.to_dict()))
    (tmp_path / "model_metadata.json").write_text(
        json.dumps(
            {
                "model_version": "test-model",
                "feature_schema_version": "test-schema",
                "calibration_method": "raw",
                "default_operating_mode": "BALANCED",
                "model_status": "LOCAL",
            }
        )
    )
    (tmp_path / "thresholds.json").write_text(
        json.dumps(
            {
                "default_mode": "BALANCED",
                "operating_modes": {
                    "BALANCED": operating_mode("BALANCED", 0.4),
                    "HIGH_PRECISION": operating_mode("HIGH_PRECISION", 0.8),
                },
            }
        )
    )
    applications = [frame.iloc[index][transformer.required_inputs].to_dict() for index in (0, 7)]
    return tmp_path, applications


def server_environment(model_dir, port=None):
    """Point a subprocess at this checkout and a local model directory."""
    env = os.environ.copy()
    env["MODEL_DIR"] = str(model_dir)
    env.pop("AIP_STORAGE_URI", None)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH", "")]))
    if port is not None:
        env["AIP_HTTP_PORT"] = str(port)
    return env


def request_json(port, method, path, payload=None):
    """Send an HTTP request and return its status, headers, and JSON body."""
    body = None if payload is None else payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    headers = {} if body is None else {"Content-Type": "application/json"}
    with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as connection:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), json.loads(response.read())


def assert_prediction_contract(request, response, expected_modes, expected_thresholds):
    """Check the response shape and model metadata without pinning a score."""
    predictions = response["predictions"]
    assert isinstance(predictions, list)
    assert len(predictions) == len(request["instances"])
    for prediction, mode, threshold in zip(predictions, expected_modes, expected_thresholds, strict=True):
        probability = prediction["commission_probability"]
        assert isinstance(probability, (int, float)) and not isinstance(probability, bool)
        assert math.isfinite(probability) and 0 <= probability <= 1
        assert prediction["operating_mode"] == mode
        assert prediction["threshold"] == threshold
        assert prediction["predicted_pathway"] in {"COMMISSION_RISK", "STAFF"}
        assert prediction["predicted_pathway"] == ("COMMISSION_RISK" if probability >= threshold else "STAFF")
        assert prediction["model_version"] == "test-model"
        assert prediction["feature_schema_version"] == "test-schema"
        assert prediction["model_status"] == "LOCAL"


def configure_fake_gcs(monkeypatch, source, destination, excluded=()):
    """Make the GCS SDK copy real fixture files into the server's temp directory."""
    blobs = []
    for name in BUNDLE_FILES:
        if name in excluded:
            continue
        blob = Mock()
        blob.name = GCS_FIXTURE_PREFIX + name
        blob.download_to_filename.side_effect = lambda path, file=source / name: shutil.copyfile(file, path)
        blobs.append(blob)
    bucket = Mock()
    bucket.list_blobs.return_value = blobs
    client = Mock()
    client.bucket.return_value = bucket
    monkeypatch.setattr(storage, "Client", Mock(return_value=client))
    make_temp_dir = Mock(return_value=str(destination))
    monkeypatch.setattr(tempfile, "mkdtemp", make_temp_dir)
    monkeypatch.delenv("MODEL_DIR", raising=False)
    monkeypatch.setenv("AIP_STORAGE_URI", GCS_FIXTURE_URI)
    return client, bucket, make_temp_dir


def import_server_for_gcs_startup():
    """Import the serving module afresh so its global predictor initializes."""
    spec = importlib.util.spec_from_file_location("model_deploy_gcs_startup_test", SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def live_server(model_bundle):
    """Start the actual server on a free local port and stop it after the test."""
    model_dir, _ = model_bundle
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, str(SERVER_PATH)],
        cwd=ROOT,
        env=server_environment(model_dir, port),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail(f"Prediction server exited during startup: {process.stdout.read()}")
            try:
                status, _, _ = request_json(port, "GET", "/health")
                if status == 200:
                    break
            except (OSError, HTTPException):
                time.sleep(0.1)
        else:
            pytest.fail("Prediction server did not become healthy within 20 seconds")
        yield port
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=5)


class TestModelServerHTTP:
    """Integration tests for the HTTP server and real predictor together."""

    def test_health_and_prediction_with_real_bundle(self, live_server, model_bundle):
        """Serve two model inputs and honor the request and instance modes."""
        _, applications = model_bundle

        health_status, health_headers, health = request_json(live_server, "GET", "/health")
        assert health_status == 200
        assert health_headers["Content-Type"] == "application/json"
        assert health == {"status": "ok"}

        request = {
            "instances": [
                {"model_inputs": applications[0]},
                {"model_inputs": applications[1], "operating_mode": "HIGH_PRECISION"},
            ],
            "parameters": {"operating_mode": "BALANCED"},
        }
        status, headers, response = request_json(live_server, "POST", "/predict", request)

        assert status == 200
        assert headers["Content-Type"] == "application/json"
        assert_prediction_contract(request, response, ("BALANCED", "HIGH_PRECISION"), (0.4, 0.8))

    def test_incomplete_bundle_prevents_startup(self, tmp_path):
        """Reject a missing model bundle before the HTTP listener starts."""
        result = subprocess.run(
            [sys.executable, str(SERVER_PATH)],
            cwd=ROOT,
            env=server_environment(tmp_path),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

        assert result.returncode != 0
        assert "Model bundle is incomplete" in result.stderr

    def test_bad_requests_return_json_and_keep_server_running(self, live_server, model_bundle):
        """Client errors get deliberate HTTP responses without dropping the listener."""
        _, applications = model_bundle
        cases = (
            (b"{", "invalid JSON request body"),
            ({"instances": {}}, "instances must be a list"),
            ({"instances": [{"model_inputs": applications[0], "operating_mode": "UNKNOWN"}]}, "unknown operating mode"),
        )
        for payload, message in cases:
            status, headers, response = request_json(live_server, "POST", "/predict", payload)
            assert status == 400
            assert headers["Content-Type"] == "application/json"
            assert response == {"error": message}

        status, _, response = request_json(live_server, "GET", "/health")
        assert status == 200
        assert response == {"status": "ok"}


class TestModelServerGCSStartup:
    """Exercise the cloud environment path with offline GCS responses."""

    def test_downloads_complete_bundle_and_initializes_predictor(self, model_bundle, monkeypatch, tmp_path):
        source, applications = model_bundle
        destination = tmp_path / "downloaded"
        client, bucket, make_temp_dir = configure_fake_gcs(monkeypatch, source, destination)

        server = import_server_for_gcs_startup()

        client.bucket.assert_called_once_with("fixture-models")
        bucket.list_blobs.assert_called_once_with(prefix=GCS_FIXTURE_PREFIX)
        make_temp_dir.assert_called_once_with(prefix="landmarkers-model-")
        assert server.PREDICTOR.bundle_directory == destination
        for name in BUNDLE_FILES:
            assert (destination / name).read_bytes() == (source / name).read_bytes()
        request = {"instances": [{"model_inputs": applications[0]}], "parameters": {"operating_mode": "BALANCED"}}
        response = {"predictions": [server.PREDICTOR.predict(applications[0], "BALANCED")]}
        assert_prediction_contract(request, response, ("BALANCED",), (0.4,))

    def test_incomplete_gcs_bundle_stops_predictor_initialization(self, model_bundle, monkeypatch, tmp_path):
        source, _ = model_bundle
        destination = tmp_path / "incomplete-download"
        client, bucket, make_temp_dir = configure_fake_gcs(
            monkeypatch, source, destination, excluded={"thresholds.json"}
        )

        with pytest.raises(ValueError, match="Model bundle is incomplete:.*thresholds.json"):
            import_server_for_gcs_startup()

        client.bucket.assert_called_once_with("fixture-models")
        bucket.list_blobs.assert_called_once_with(prefix=GCS_FIXTURE_PREFIX)
        make_temp_dir.assert_called_once_with(prefix="landmarkers-model-")
        assert sorted(path.name for path in destination.iterdir()) == sorted(set(BUNDLE_FILES) - {"thresholds.json"})
