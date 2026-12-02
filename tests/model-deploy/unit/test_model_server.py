"""Unit tests for the Vertex prediction server."""

import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import Mock, call

import pytest

SERVER_PATH = Path(__file__).resolve().parents[3] / "model-deploy" / "model_server.py"


@pytest.fixture
def server(monkeypatch, tmp_path):
    """Import the server with a fake predictor instead of a model bundle."""
    from modeling import predictor

    fake_predictor = Mock()
    monkeypatch.setattr(predictor, "PathwayPredictor", Mock(return_value=fake_predictor))
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    spec = importlib.util.spec_from_file_location("model_deploy_server_test", SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def handler(server):
    """Make a handler without opening a socket."""
    instance = object.__new__(server.Handler)
    instance.send_json = Mock()
    instance.headers = {}
    instance.rfile = io.BytesIO()
    return instance


def set_post_body(handler, payload):
    """Supply a raw or JSON-encoded request to the in-memory handler."""
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    handler.path = "/predict"
    handler.headers = {"Content-Length": str(len(body))}
    handler.rfile = io.BytesIO(body)


class TestDownloadModel:
    """Tests for downloading a model bundle from GCS."""

    @pytest.mark.parametrize("uri", ["/local/model", "https://bucket/model", "gs:///model"])
    def test_rejects_invalid_uri(self, server, tmp_path, uri):
        with pytest.raises(ValueError, match="Expected a gs:// model URI"):
            server.download_model(uri, tmp_path / "bundle")

    def test_raises_when_prefix_has_no_files(self, server, monkeypatch, tmp_path):
        bucket = Mock()
        bucket.list_blobs.return_value = []
        client = Mock()
        client.bucket.return_value = bucket
        monkeypatch.setattr(server.storage, "Client", Mock(return_value=client))

        with pytest.raises(FileNotFoundError, match="No model files found"):
            server.download_model("gs://models/run-1", tmp_path / "bundle")

        client.bucket.assert_called_once_with("models")
        bucket.list_blobs.assert_called_once_with(prefix="run-1/")

    def test_downloads_nested_files(self, server, monkeypatch, tmp_path):
        def make_blob(name, contents):
            blob = Mock(name=name)
            blob.name = name
            blob.download_to_filename.side_effect = lambda path: Path(path).write_text(contents)
            return blob

        root_blob = make_blob("run-1/model.cbm", "model")
        nested_blob = make_blob("run-1/config/schema.json", "schema")
        directory_blob = make_blob("run-1/", "unused")
        bucket = Mock()
        bucket.list_blobs.return_value = [root_blob, nested_blob, directory_blob]
        client = Mock()
        client.bucket.return_value = bucket
        monkeypatch.setattr(server.storage, "Client", Mock(return_value=client))
        destination = tmp_path / "bundle"

        result = server.download_model("gs://models/run-1/", destination)

        assert result == destination
        assert (destination / "model.cbm").read_text() == "model"
        assert (destination / "config" / "schema.json").read_text() == "schema"
        directory_blob.download_to_filename.assert_not_called()
        bucket.list_blobs.assert_called_once_with(prefix="run-1/")


class TestLoadPredictor:
    """Tests for selecting and loading the model directory."""

    def test_local_directory_takes_precedence(self, server, monkeypatch, tmp_path):
        local_dir = tmp_path / "local"
        monkeypatch.setenv("MODEL_DIR", str(local_dir))
        monkeypatch.setenv("AIP_STORAGE_URI", "gs://models/run-1")
        download = Mock()
        predictor = Mock(return_value="predictor")
        monkeypatch.setattr(server, "download_model", download)
        monkeypatch.setattr(server, "PathwayPredictor", predictor)

        assert server.load_predictor() == "predictor"
        predictor.assert_called_once_with(local_dir)
        download.assert_not_called()

    def test_downloads_gcs_bundle_before_loading(self, server, monkeypatch, tmp_path):
        monkeypatch.delenv("MODEL_DIR")
        monkeypatch.setenv("AIP_STORAGE_URI", "gs://models/run-1")
        model_dir = tmp_path / "downloaded"
        monkeypatch.setattr(server.tempfile, "mkdtemp", Mock(return_value=str(model_dir)))
        calls = []
        monkeypatch.setattr(server, "download_model", lambda uri, path: calls.append((uri, path)))
        monkeypatch.setattr(server, "PathwayPredictor", lambda path: calls.append(("load", path)))

        server.load_predictor()

        assert calls == [("gs://models/run-1", model_dir), ("load", model_dir)]

    def test_requires_model_location(self, server, monkeypatch):
        monkeypatch.delenv("MODEL_DIR")
        monkeypatch.delenv("AIP_STORAGE_URI", raising=False)

        with pytest.raises(RuntimeError, match="MODEL_DIR or AIP_STORAGE_URI must be set"):
            server.load_predictor()


class TestHandler:
    """Tests for the prediction HTTP routes."""

    def test_send_json_sets_headers_and_body(self, server):
        handler = object.__new__(server.Handler)
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = io.BytesIO()

        handler.send_json(200, {"status": "ok"})

        body = handler.wfile.getvalue()
        assert json.loads(body) == {"status": "ok"}
        handler.send_response.assert_called_once_with(200)
        handler.send_header.assert_any_call("Content-Type", "application/json")
        handler.send_header.assert_any_call("Content-Length", str(len(body)))
        handler.end_headers.assert_called_once_with()

    @pytest.mark.parametrize(
        ("path", "expected"),
        [("/health", (200, {"status": "ok"})), ("/missing", (404, {"error": "not found"}))],
    )
    def test_get_routes(self, handler, path, expected):
        handler.path = path

        handler.do_GET()

        handler.send_json.assert_called_once_with(*expected)

    def test_predicts_raw_and_wrapped_instances_in_order(self, server, handler):
        handler.path = "/predict"
        request = {
            "instances": [
                {"feature_borough": "MANHATTAN"},
                {"model_inputs": {"feature_borough": "QUEENS"}, "operating_mode": "FAST"},
            ],
            "parameters": {"operating_mode": "BALANCED"},
        }
        body = json.dumps(request).encode()
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        server.PREDICTOR.predict.side_effect = [{"result": 1}, {"result": 2}]

        handler.do_POST()

        assert server.PREDICTOR.predict.call_args_list == [
            call({"feature_borough": "MANHATTAN"}, "BALANCED"),
            call({"feature_borough": "QUEENS"}, "FAST"),
        ]
        handler.send_json.assert_called_once_with(200, {"predictions": [{"result": 1}, {"result": 2}]})

    def test_predicts_one_instance_without_operating_mode(self, server, handler):
        handler.path = "/predict"
        body = json.dumps({"instances": [{"model_inputs": {"feature_borough": "BRONX"}}]}).encode()
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        server.PREDICTOR.predict.return_value = {"result": 1}

        handler.do_POST()

        server.PREDICTOR.predict.assert_called_once_with({"feature_borough": "BRONX"}, None)
        handler.send_json.assert_called_once_with(200, {"predictions": [{"result": 1}]})

    def test_predicts_empty_instances(self, server, handler):
        handler.path = "/predict"
        handler.rfile = io.BytesIO(b"{}")
        handler.headers = {"Content-Length": "2"}

        handler.do_POST()

        server.PREDICTOR.predict.assert_not_called()
        handler.send_json.assert_called_once_with(200, {"predictions": []})

    def test_unknown_post_route_does_not_predict(self, server, handler):
        handler.path = "/missing"

        handler.do_POST()

        handler.send_json.assert_called_once_with(404, {"error": "not found"})
        server.PREDICTOR.predict.assert_not_called()

    def test_malformed_json_returns_client_error(self, server, handler):
        set_post_body(handler, b"{")

        handler.do_POST()

        handler.send_json.assert_called_once_with(400, {"error": "invalid JSON request body"})
        server.PREDICTOR.predict.assert_not_called()

    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ([], "request body must be an object"),
            ({"instances": {}}, "instances must be a list"),
            ({"instances": [None]}, "each instance must be an object"),
            ({"instances": [{"model_inputs": []}]}, "model_inputs must be an object"),
            ({"instances": [], "parameters": []}, "parameters must be an object"),
            ({"instances": [{"operating_mode": 3}]}, "operating_mode must be a string"),
        ],
    )
    def test_wrong_shaped_request_returns_client_error(self, server, handler, payload, message):
        set_post_body(handler, payload)

        handler.do_POST()

        handler.send_json.assert_called_once_with(400, {"error": message})
        server.PREDICTOR.predict.assert_not_called()

    def test_unknown_operating_mode_returns_client_error(self, server, handler):
        set_post_body(
            handler, {"instances": [{"model_inputs": {"feature_borough": "QUEENS"}, "operating_mode": "UNKNOWN"}]}
        )
        server.PREDICTOR.predict.side_effect = ValueError("Unknown operating mode: UNKNOWN")

        handler.do_POST()

        server.PREDICTOR.predict.assert_called_once_with({"feature_borough": "QUEENS"}, "UNKNOWN")
        handler.send_json.assert_called_once_with(400, {"error": "unknown operating mode"})

    @pytest.mark.parametrize("failure", [RuntimeError("internal failure"), ValueError("invalid model state")])
    def test_unexpected_predictor_failure_returns_server_error(self, server, handler, failure):
        set_post_body(handler, {"instances": [{"feature_borough": "QUEENS"}]})
        server.PREDICTOR.predict.side_effect = failure

        handler.do_POST()

        server.PREDICTOR.predict.assert_called_once_with({"feature_borough": "QUEENS"}, None)
        handler.send_json.assert_called_once_with(500, {"error": "prediction failed"})


class TestMain:
    """Tests for starting the HTTP server."""

    @pytest.mark.parametrize(("configured_port", "expected_port"), [(None, 8080), ("9090", 9090)])
    def test_uses_configured_port(self, server, monkeypatch, configured_port, expected_port):
        if configured_port is None:
            monkeypatch.delenv("AIP_HTTP_PORT", raising=False)
        else:
            monkeypatch.setenv("AIP_HTTP_PORT", configured_port)
        http_server = Mock()
        factory = Mock(return_value=http_server)
        monkeypatch.setattr(server, "ThreadingHTTPServer", factory)

        server.main()

        factory.assert_called_once_with(("0.0.0.0", expected_port), server.Handler)
        http_server.serve_forever.assert_called_once_with()
