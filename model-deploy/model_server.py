"""Small HTTP server used by the Vertex AI custom prediction container."""

from __future__ import annotations

import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from google.cloud import storage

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

    return PathwayPredictor(model_dir)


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
            self.send_json(200, {"status": "ok"})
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
            predictions.append(PREDICTOR.predict(application, operating_mode))

        self.send_json(200, {"predictions": predictions})


def main() -> None:
    """Start the HTTP server on Vertex's configured port."""
    port = int(os.getenv("AIP_HTTP_PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Serving predictions on port {port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
