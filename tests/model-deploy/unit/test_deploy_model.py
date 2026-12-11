"""Unit tests for the deployment CLI, with Vertex AI replaced by mocks.

These tests check the requests sent to Vertex AI; they do not create cloud resources.
"""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

# The deployment script lives outside a Python package, so tests load it by path.
DEPLOY_PATH = Path(__file__).resolve().parents[3] / "model-deploy" / "deploy_model.py"


@pytest.fixture
def deploy_module():
    """Load deploy_model.py so each test can call its main function directly."""
    spec = importlib.util.spec_from_file_location("model_deploy_script_test", DEPLOY_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def vertex(monkeypatch, deploy_module):
    """Provide fake Vertex resources without making Google Cloud requests."""
    # Upload and endpoint creation return resources that main() later waits on.
    model = Mock()
    model.resource_name = "projects/test/locations/us-central1/models/123"
    endpoint = Mock()
    endpoint.resource_name = "projects/test/locations/us-central1/endpoints/456"
    endpoint.name = endpoint.resource_name
    client = Mock()
    client.Model.upload.return_value = model
    client.Endpoint.create.return_value = endpoint
    client.Endpoint.return_value = endpoint
    # Patch the script's reference so every call inside main() uses this client.
    monkeypatch.setattr(deploy_module, "aiplatform", client)
    return client, model, endpoint


class TestDeployMain:
    """Tests for the deployment command arguments and Vertex calls."""

    @staticmethod
    def set_required_args(monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "deploy_model.py",
                "--project",
                "test",
                "--model-artifact-uri",
                "gs://models/run-1",
                "--serving-image-uri",
                "registry/image:latest",
            ],
        )

    def test_requires_project_artifact_and_image(self, deploy_module, monkeypatch):
        """Missing required CLI options should make argparse exit with code 2."""
        # sys.argv supplies the command-line arguments parsed by main().
        for arguments in (
            [],
            ["--project", "test"],
            ["--project", "test", "--model-artifact-uri", "gs://models/run-1"],
        ):
            monkeypatch.setattr(sys, "argv", ["deploy_model.py", *arguments])

            with pytest.raises(SystemExit) as error:
                deploy_module.main()

            assert error.value.code == 2

    def test_deploys_with_defaults(self, deploy_module, vertex, monkeypatch):
        """Default options should register the model and deploy one CPU replica."""
        client, model, endpoint = vertex
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "deploy_model.py",
                "--project",
                "test",
                "--model-artifact-uri",
                "gs://models/run-1",
                "--serving-image-uri",
                "registry/image:latest",
            ],
        )

        deploy_module.main()

        # Check the Vertex request fields, including the container's HTTP routes.
        client.init.assert_called_once_with(project="test", location="us-central1")
        client.Model.upload.assert_called_once_with(
            display_name="landmarkers-ai-pathway",
            artifact_uri="gs://models/run-1",
            serving_container_image_uri="registry/image:latest",
            serving_container_ports=[8080],
            serving_container_health_route="/health",
            serving_container_predict_route="/predict",
        )
        # The CLI calls wait() for the uploaded model and the new endpoint.
        model.wait.assert_called_once_with()
        client.Endpoint.create.assert_called_once_with(display_name="landmarkers-ai-pathway-endpoint")
        endpoint.wait.assert_called_once_with()
        # Comparing all arguments also checks that no service account is added by default.
        model.deploy.assert_called_once_with(
            endpoint=endpoint,
            deployed_model_display_name="landmarkers-ai-pathway",
            machine_type="n1-standard-2",
            min_replica_count=1,
            max_replica_count=1,
            traffic_percentage=100,
            deploy_request_timeout=1800,
        )

    def test_passes_custom_settings_and_service_account(self, deploy_module, vertex, monkeypatch):
        """Explicit CLI options should reach the matching Vertex API calls."""
        client, model, endpoint = vertex
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "deploy_model.py",
                "--project",
                "test",
                "--region",
                "europe-west1",
                "--model-artifact-uri",
                "gs://models/run-1",
                "--serving-image-uri",
                "registry/image:latest",
                "--endpoint-display-name",
                "custom-endpoint",
                "--model-display-name",
                "custom-model",
                "--machine-type",
                "n1-standard-4",
                "--service-account",
                "predict@test.iam.gserviceaccount.com",
            ],
        )

        deploy_module.main()

        client.init.assert_called_once_with(project="test", location="europe-west1")
        assert client.Model.upload.call_args.kwargs["display_name"] == "custom-model"
        client.Endpoint.create.assert_called_once_with(display_name="custom-endpoint")
        # The optional service account is passed through to model.deploy().
        assert model.deploy.call_args.kwargs == {
            "endpoint": endpoint,
            "deployed_model_display_name": "custom-model",
            "machine_type": "n1-standard-4",
            "min_replica_count": 1,
            "max_replica_count": 1,
            "traffic_percentage": 100,
            "deploy_request_timeout": 1800,
            "service_account": "predict@test.iam.gserviceaccount.com",
        }

    def test_upload_failure_stops_before_endpoint_creation(self, deploy_module, vertex, monkeypatch):
        client, model, endpoint = vertex
        self.set_required_args(monkeypatch)
        client.Model.upload.side_effect = RuntimeError("upload unavailable")

        with pytest.raises(RuntimeError, match="upload unavailable"):
            deploy_module.main()

        client.Model.upload.assert_called_once()
        model.wait.assert_not_called()
        client.Endpoint.create.assert_not_called()
        endpoint.wait.assert_not_called()
        model.deploy.assert_not_called()

    def test_endpoint_creation_failure_stops_before_deploy(self, deploy_module, vertex, monkeypatch):
        client, model, endpoint = vertex
        self.set_required_args(monkeypatch)
        client.Endpoint.create.side_effect = RuntimeError("endpoint unavailable")

        with pytest.raises(RuntimeError, match="endpoint unavailable"):
            deploy_module.main()

        client.Model.upload.assert_called_once()
        model.wait.assert_called_once_with()
        client.Endpoint.create.assert_called_once()
        endpoint.wait.assert_not_called()
        model.deploy.assert_not_called()

    def test_deploy_failure_does_not_report_ready_endpoint(self, deploy_module, vertex, monkeypatch, capsys):
        client, model, endpoint = vertex
        self.set_required_args(monkeypatch)
        model.deploy.side_effect = RuntimeError("deployment unavailable")

        with pytest.raises(RuntimeError, match="deployment unavailable"):
            deploy_module.main()

        client.Model.upload.assert_called_once()
        model.wait.assert_called_once_with()
        client.Endpoint.create.assert_called_once()
        endpoint.wait.assert_called_once_with()
        model.deploy.assert_called_once()
        assert "The endpoint is ready" not in capsys.readouterr().out

    @staticmethod
    def set_existing_endpoint_args(monkeypatch, tmp_path, gate_status="passed", candidate_schema=None):
        gate = tmp_path / "gate_result.json"
        gate.write_text(json.dumps({"status": gate_status, "model_output_uri": "gs://models/runs/run-1/"}))
        candidate = tmp_path / "candidate.json"
        production = tmp_path / "production.json"
        candidate.write_text(
            json.dumps(candidate_schema if candidate_schema is not None else {"model_features": ["a"]})
        )
        production.write_text(json.dumps({"model_features": ["a"]}))
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "deploy_model.py",
                "--project",
                "test",
                "--model-artifact-uri",
                "gs://models/runs/run-1/model/",
                "--serving-image-uri",
                "registry/image:run-1",
                "--existing-endpoint",
                "projects/test/locations/us-central1/endpoints/456",
                "--gate-result",
                str(gate),
                "--candidate-schema",
                str(candidate),
                "--production-schema",
                str(production),
            ],
        )

    def test_existing_endpoint_uses_passed_gate_without_creating_endpoint(
        self, deploy_module, vertex, monkeypatch, tmp_path
    ):
        client, model, endpoint = vertex
        self.set_existing_endpoint_args(monkeypatch, tmp_path)
        deploy_module.main()
        client.Endpoint.assert_called_once_with("projects/test/locations/us-central1/endpoints/456")
        client.Endpoint.create.assert_not_called()
        model.deploy.assert_called_once()
        assert model.deploy.call_args.kwargs["endpoint"] is endpoint

    @pytest.mark.parametrize(
        ("gate_status", "candidate_schema"),
        [("failed", None), ("passed", {"model_features": ["different"]})],
    )
    def test_existing_endpoint_rejects_failed_gate_or_schema_change_before_cloud_calls(
        self, deploy_module, vertex, monkeypatch, tmp_path, gate_status, candidate_schema
    ):
        client, model, endpoint = vertex
        self.set_existing_endpoint_args(monkeypatch, tmp_path, gate_status, candidate_schema)
        with pytest.raises(SystemExit) as error:
            deploy_module.main()
        assert error.value.code == 2
        client.init.assert_not_called()
        client.Model.upload.assert_not_called()
        client.Endpoint.create.assert_not_called()
        model.deploy.assert_not_called()

    def test_validate_only_makes_no_cloud_calls(self, deploy_module, vertex, monkeypatch, tmp_path):
        client, model, endpoint = vertex
        self.set_existing_endpoint_args(monkeypatch, tmp_path)
        sys.argv.append("--validate-only")
        deploy_module.main()
        client.init.assert_not_called()
        client.Model.upload.assert_not_called()
        model.deploy.assert_not_called()

    def test_staged_deployment_records_new_model_at_zero_traffic(self, deploy_module, vertex, monkeypatch, tmp_path):
        client, model, endpoint = vertex
        self.set_existing_endpoint_args(monkeypatch, tmp_path)
        endpoint.resource_name = "projects/123456789/locations/us-central1/endpoints/456"
        endpoint.list_models.side_effect = [
            [type("Deployed", (), {"id": "111"})()],
            [type("Deployed", (), {"id": "111"})(), type("Deployed", (), {"id": "222"})()],
        ]
        record = tmp_path / "staged.json"
        sys.argv.extend(["--traffic-percentage", "0", "--deployment-record", str(record)])
        deploy_module.main()
        assert model.deploy.call_args.kwargs["traffic_percentage"] == 0
        saved = json.loads(record.read_text())
        assert saved["deployed_model_id"] == "222"
        assert saved["endpoint"] == "projects/test/locations/us-central1/endpoints/456"
