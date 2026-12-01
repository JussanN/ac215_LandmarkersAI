"""Small HTTP server used by the Vertex AI custom prediction container."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from google.cloud import storage

from modeling.model_features import project_front_facade
from modeling.predictor import PathwayPredictor


def download_model(uri: str, destination: Path) -> Path:
    """Download every object under a GCS model prefix."""
    parsed = urlparse(uri)
    if parsed.scheme != "gs" or not parsed.netloc:
        raise ValueError(f"Expected a gs:// model URI, got: {uri}")

    prefix = parsed.path.lstrip("/").rstrip("/") + "/"
    bucket = storage.Client().bucket(parsed.netloc)
    destination.mkdir(parents=True, exist_ok=True)

    blobs = list(bucket.list_blobs(prefix=prefix))
    if not blobs:
        raise FileNotFoundError(f"No model files found under {uri}")

    for blob in blobs:
        relative_name = blob.name[len(prefix) :]
        if not relative_name:
            continue
        target = destination / relative_name
        if not target.resolve().is_relative_to(destination.resolve()):
            raise ValueError("Invalid object path in model bundle")
        target.parent.mkdir(parents=True, exist_ok=True)
        blob.download_to_filename(target)

    return destination


def load_predictor() -> PathwayPredictor:
    """Load the bundle from Vertex's AIP_STORAGE_URI or a local test path."""
    local_dir = os.getenv("MODEL_DIR")
    if local_dir:
        model_dir = Path(local_dir)
    else:
        storage_uri = os.getenv("AIP_STORAGE_URI")
        if not storage_uri:
            raise RuntimeError("MODEL_DIR or AIP_STORAGE_URI must be set")
        model_dir = Path(tempfile.mkdtemp(prefix="landmarkers-model-"))
        download_model(storage_uri, model_dir)

    if os.getenv("MODEL_GATE_REQUIRED") == "1":
        verify_gate(model_dir)
    return PathwayPredictor(model_dir)


def verify_gate(directory: Path) -> None:
    """Require the exact files evaluated by the release job before loading the classifier."""
    report = json.loads((directory / "model-gate.json").read_text())
    metadata = json.loads((directory / "model_metadata.json").read_text())
    if report.get("passed") is not True or report.get("release_id") != metadata["model_version"]:
        raise ValueError("Model release failed approval or version check")
    expected = report["files"]
    files = {p.name for p in directory.iterdir() if p.is_file() and p.name != "model-gate.json"}
    if set(expected) != files:
        raise ValueError("Model bundle files differ from release gate")
    for name in files:
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected[name]:
            raise ValueError(f"Model bundle checksum mismatch: {name}")


PREDICTOR = load_predictor()


class Handler(BaseHTTPRequestHandler):
    """Implement Vertex-compatible health and prediction routes."""

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - required HTTP handler name
        if self.path == "/health":
            health = {"status": "ok"}
            if os.getenv("MODEL_GATE_REQUIRED") == "1":
                health["model_version"] = PREDICTOR.metadata["model_version"]
            self.send_json(200, health)
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - required HTTP handler name
        if self.path != "/predict":
            self.send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length))
        instances = request.get("instances", [])
        parameters = request.get("parameters", {})
        predictions = []

        for instance in instances:
            # Accept either raw model_inputs or a wrapper containing them.
            application = instance.get("model_inputs", instance)
            operating_mode = instance.get(
                "operating_mode",
                parameters.get("operating_mode"),
            )
            application, omitted = project_front_facade(application, PREDICTOR.transformer)
            prediction = PREDICTOR.predict(application, operating_mode)
            if omitted:
                prediction["front_facade_omitted"] = True
            predictions.append(prediction)

        self.send_json(200, {"predictions": predictions})


def main() -> None:
    """Start the HTTP server on Vertex's configured port."""
    port = int(os.getenv("AIP_HTTP_PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Serving predictions on port {port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
