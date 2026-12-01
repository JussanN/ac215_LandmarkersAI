"""Smoke-test the built prediction image through its normal startup command."""

import json
import math
import os
from pathlib import Path
import subprocess
import time
import unittest
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[3]
PROTOTYPE = ROOT / "artifacts/models/lpc_pathway/prototype-2025-v1"
SAMPLE_REQUEST = ROOT / "model-deploy/request.json"
IMAGE = os.environ.get("MODEL_DEPLOY_IMAGE", "landmarkers-model-deploy:local")


class ModelDeploymentContainerTests(unittest.TestCase):
    """Verify the shipped image with a tracked prototype, not a cloud artifact."""

    def docker(self, *args, timeout=30):
        result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=False)
        if result.returncode:
            self.fail(f"docker {' '.join(args)} failed: {result.stderr.strip() or result.stdout.strip()}")
        return result.stdout.strip()

    def container_logs(self, container_id):
        result = subprocess.run(
            ["docker", "logs", "--tail", "60", container_id], capture_output=True, text=True, timeout=15, check=False
        )
        return (result.stdout + result.stderr).strip()

    def remove_container(self, container_id):
        result = subprocess.run(
            ["docker", "rm", "--force", container_id], capture_output=True, text=True, timeout=20, check=False
        )
        if result.returncode:
            self.fail(f"Could not remove test container {container_id}: {result.stderr.strip()}")

    def test_image_starts_and_predicts_with_prototype(self):
        required = ("model.cbm", "calibrator.pkl", "feature_schema.json", "model_metadata.json", "thresholds.json")
        for name in required:
            self.assertTrue((PROTOTYPE / name).is_file(), f"Missing prototype bundle file: {name}")
        request = json.loads(SAMPLE_REQUEST.read_text(encoding="utf-8"))
        metadata = json.loads((PROTOTYPE / "model_metadata.json").read_text(encoding="utf-8"))
        thresholds = json.loads((PROTOTYPE / "thresholds.json").read_text(encoding="utf-8"))
        self.assertTrue(request["instances"], "The sample request must include at least one instance")

        image_check = subprocess.run(
            ["docker", "image", "inspect", IMAGE], capture_output=True, text=True, timeout=20, check=False
        )
        self.assertEqual(
            image_check.returncode,
            0,
            f"Build the image first: docker build -f model-deploy/Dockerfile -t {IMAGE} .\n{image_check.stderr}",
        )
        container_id = self.docker(
            "run",
            "--detach",
            "--publish",
            "127.0.0.1::8080",
            "--env",
            "MODEL_DIR=/test-model",
            "--mount",
            f"type=bind,source={PROTOTYPE},target=/test-model,readonly",
            IMAGE,
            timeout=60,
        )
        self.addCleanup(self.remove_container, container_id)
        bindings = self.docker("port", container_id, "8080/tcp").splitlines()
        ports = [binding.rsplit(":", 1)[-1] for binding in bindings if binding.startswith("127.0.0.1:")]
        self.assertEqual(len(ports), 1, f"Expected one loopback port binding, got {bindings}")
        base_url = f"http://127.0.0.1:{int(ports[0])}"
        http = build_opener(ProxyHandler({}))

        deadline = time.monotonic() + 90
        last_error = "no response"
        while time.monotonic() < deadline:
            if self.docker("inspect", "--format", "{{.State.Running}}", container_id) != "true":
                self.fail(f"Prediction container exited before becoming healthy.\n{self.container_logs(container_id)}")
            try:
                with http.open(base_url + "/health", timeout=3) as response:
                    health = json.load(response)
                    if response.status == 200 and health == {"status": "ok"}:
                        break
                    last_error = f"unexpected health response: HTTP {response.status}, {health!r}"
            except (HTTPException, HTTPError, URLError, TimeoutError, ValueError) as exc:
                last_error = str(exc)
            time.sleep(0.5)
        else:
            self.fail(
                f"Prediction container did not become healthy within 90 seconds: {last_error}\n"
                f"{self.container_logs(container_id)}"
            )

        prediction_request = Request(
            base_url + "/predict",
            data=SAMPLE_REQUEST.read_bytes(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with http.open(prediction_request, timeout=15) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get_content_type(), "application/json")
                payload = json.load(response)
        except (HTTPException, HTTPError, URLError, TimeoutError, ValueError) as exc:
            self.fail(f"Prediction request failed: {exc}\n{self.container_logs(container_id)}")

        predictions = payload.get("predictions") if isinstance(payload, dict) else None
        self.assertIsInstance(predictions, list, f"Invalid prediction response: {payload!r}")
        self.assertEqual(len(predictions), len(request["instances"]))
        for instance, prediction in zip(request["instances"], predictions, strict=True):
            self.assertIsInstance(prediction, dict, f"Invalid prediction entry: {prediction!r}")
            mode = instance.get("operating_mode", request.get("parameters", {}).get("operating_mode"))
            mode = mode or thresholds["default_mode"]
            self.assertIn(mode, thresholds["operating_modes"])
            probability = prediction.get("commission_probability")
            self.assertIsInstance(probability, (int, float))
            self.assertNotIsInstance(probability, bool)
            self.assertTrue(math.isfinite(probability) and 0 <= probability <= 1)
            self.assertEqual(prediction.get("operating_mode"), mode)
            expected_threshold = float(thresholds["operating_modes"][mode]["threshold"])
            self.assertIsInstance(prediction.get("threshold"), (int, float))
            self.assertAlmostEqual(prediction.get("threshold"), expected_threshold)
            self.assertIn(prediction.get("predicted_pathway"), {"STAFF", "COMMISSION_RISK"})
            expected_pathway = "COMMISSION_RISK" if probability >= expected_threshold else "STAFF"
            self.assertEqual(prediction["predicted_pathway"], expected_pathway)
            self.assertEqual(prediction.get("model_version"), metadata["model_version"])
            self.assertEqual(prediction.get("feature_schema_version"), metadata["feature_schema_version"])


if __name__ == "__main__":
    unittest.main()
