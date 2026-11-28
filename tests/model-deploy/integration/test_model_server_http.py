"""Exercise the real prediction server over HTTP with a small saved model bundle."""

import json
import os
import pickle
import socket
import subprocess
import sys
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path

import pandas as pd
import pytest
from catboost import CatBoostClassifier

from modeling.calibration import ProbabilityCalibrator
from modeling.model_features import ModelFeatureTransformer


ROOT = Path(__file__).resolve().parents[3]
SERVER_PATH = ROOT / "model-deploy" / "model_server.py"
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
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {} if body is None else {"Content-Type": "application/json"}
    with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as connection:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), json.loads(response.read())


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
        assert len(response["predictions"]) == 2
        for prediction, mode, threshold in zip(
            response["predictions"], ("BALANCED", "HIGH_PRECISION"), (0.4, 0.8), strict=True
        ):
            probability = prediction["commission_probability"]
            assert 0 <= probability <= 1
            assert prediction["operating_mode"] == mode
            assert prediction["threshold"] == threshold
            assert prediction["predicted_pathway"] == ("COMMISSION_RISK" if probability >= threshold else "STAFF")
            assert prediction["model_version"] == "test-model"
            assert prediction["feature_schema_version"] == "test-schema"
            assert prediction["model_status"] == "LOCAL"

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
