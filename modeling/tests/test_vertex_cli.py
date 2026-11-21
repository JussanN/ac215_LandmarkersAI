"""Tests for the reference-shaped Vertex custom Python package submission."""

from modeling.cli import AiplatformVertexClient, VertexJobConfig, submit_training_job


class FakeVertexClient:
    def __init__(self):
        self.payload = None

    def submit(self, **kwargs) -> str:
        self.payload = kwargs
        return "projects/example/locations/us-central1/customJobs/123"


def test_submitter_uses_trainer_archive_and_task_module(monkeypatch):
    config = VertexJobConfig(
        project="example",
        region="us-central1",
        trainer_package_uri="gs://training-bucket/trainer/git-sha/trainer.tar.gz",
        dataset_uri="gs://training-bucket/datasets/v1/",
        model_output_uri="gs://training-bucket/models/run-1/",
        trainer_version="git-" + "a" * 40,
        run_id="run-1",
        staging_bucket="gs://training-bucket",
    )
    client = FakeVertexClient()

    job_name = submit_training_job(client, config)

    assert job_name.endswith("/123")
    assert client.payload == {
        "config": config,
        "display_name": client.payload["display_name"],
        "package_uri": "gs://training-bucket/trainer/git-sha/trainer.tar.gz",
        "python_module": "trainer.task",
        "arguments": [
            "--dataset-uri=gs://training-bucket/datasets/v1/",
            "--model-dir=gs://training-bucket/models/run-1/model/",
            "--evaluation-dir=gs://training-bucket/models/run-1/evaluation/",
            "--run-metadata-uri=gs://training-bucket/models/run-1/run_metadata.json",
            "--trainer-version=" + "git-" + "a" * 40,
            "--run-id=run-1",
            "--project=example",
            "--config=modeling/pathway_model_config.json",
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
        trainer_package_uri="gs://training-bucket/trainer/git-sha/trainer.tar.gz",
        dataset_uri="gs://training-bucket/datasets/v1/",
        model_output_uri="gs://training-bucket/models/run-1/",
        trainer_version="git-" + "a" * 40,
        run_id="run-1",
        staging_bucket="gs://training-bucket",
        executor_image="us-docker.pkg.dev/example/trainer:latest",
        machine_type="n1-standard-8",
        replica_count=2,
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
        "python_package_gcs_uri": "gs://training-bucket/trainer/git-sha/trainer.tar.gz",
        "python_module_name": "trainer.task",
        "container_uri": "us-docker.pkg.dev/example/trainer:latest",
        "project": "example",
    }
    assert aiplatform.job.run_options == {
        "args": config.arguments,
        "replica_count": 2,
        "machine_type": "n1-standard-8",
        "base_output_dir": "gs://training-bucket/models/run-1/",
        "sync": True,
        "service_account": "ml-workflow@apcomp-215-508000.iam.gserviceaccount.com",
    }
