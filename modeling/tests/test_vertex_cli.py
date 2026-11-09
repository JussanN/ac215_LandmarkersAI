"""Tests for the reference-shaped Vertex custom Python package submission."""

from modeling.cli import AiplatformVertexClient, VertexJobConfig, submit_training_job


class FakeVertexClient:
    def __init__(self):
        self.payload = None

    def submit(self, **kwargs) -> str:
        self.payload = kwargs
        return "projects/example/locations/us-central1/customJobs/123"


def test_submitter_uses_trainer_archive_and_task_module(monkeypatch):
    monkeypatch.setattr("modeling.cli.secrets.token_hex", lambda _size: "deadbeef")
    config = VertexJobConfig(
        project="example",
        region="us-central1",
        bucket_uri="gs://training-bucket",
        dataset_manifest="gs://training-bucket/dataset_manifest.json",
        model_dir="gs://training-bucket/models/output",
    )
    client = FakeVertexClient()

    job_name = submit_training_job(client, config)

    assert job_name.endswith("/123")
    assert client.payload == {
        "config": config,
        "display_name": "landmarkers-training-deadbeef",
        "package_uri": "gs://training-bucket/trainer.tar.gz",
        "python_module": "trainer.task",
        "arguments": [
            "--dataset-manifest=gs://training-bucket/dataset_manifest.json",
            "--model-dir=gs://training-bucket/models/output",
        ],
    }


class FakeJob:
    resource_name = "projects/example/locations/us-central1/customJobs/123"

    def __init__(self, **kwargs):
        self.constructor_options = kwargs
        self.run_options = None

    def run(self, **kwargs):
        self.run_options = kwargs


class FakeAiplatform:
    def __init__(self):
        self.init_options = None
        self.job = None

    def init(self, **kwargs):
        self.init_options = kwargs

    def CustomPythonPackageTrainingJob(self, **kwargs):
        self.job = FakeJob(**kwargs)
        return self.job


def test_aiplatform_adapter_uses_reference_custom_package_job_shape():
    config = VertexJobConfig(
        project="example",
        region="us-central1",
        bucket_uri="gs://training-bucket",
        dataset_manifest="gs://training-bucket/dataset_manifest.json",
        model_dir="gs://training-bucket/models/output",
        executor_image="us-docker.pkg.dev/example/trainer:latest",
        machine_type="n1-standard-8",
        replica_count=2,
        accelerator_type="NVIDIA_TESLA_T4",
        accelerator_count=1,
    )
    aiplatform = FakeAiplatform()
    client = AiplatformVertexClient(aiplatform)

    resource_name = client.submit(
        config=config,
        display_name="landmarkers-training-test",
        package_uri=config.package_uri,
        python_module="trainer.task",
        arguments=config.arguments,
    )

    assert resource_name.endswith("/123")
    assert aiplatform.init_options == {
        "project": "example",
        "location": "us-central1",
        "staging_bucket": "gs://training-bucket",
    }
    assert aiplatform.job.constructor_options == {
        "display_name": "landmarkers-training-test",
        "python_package_gcs_uri": "gs://training-bucket/trainer.tar.gz",
        "python_module_name": "trainer.task",
        "container_uri": "us-docker.pkg.dev/example/trainer:latest",
        "project": "example",
    }
    assert aiplatform.job.run_options == {
        "model_display_name": None,
        "args": config.arguments,
        "replica_count": 2,
        "machine_type": "n1-standard-8",
        "accelerator_type": "NVIDIA_TESLA_T4",
        "accelerator_count": 1,
        "base_output_dir": "gs://training-bucket/models/output",
        "sync": False,
    }
