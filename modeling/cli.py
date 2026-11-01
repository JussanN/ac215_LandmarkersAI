"""Submit the packaged LandmarkersAI trainer as a Vertex custom Python job."""

from __future__ import annotations

from dataclasses import dataclass
import os
import secrets
from typing import Any, Protocol


DEFAULT_EXECUTOR_IMAGE = "us-docker.pkg.dev/vertex-ai/training/tf-cpu.2-17.py310:latest"


def _required_environment(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Set {name}")
    return value


@dataclass(frozen=True)
class VertexJobConfig:
    """The reference-shaped configuration for one trainer package job."""

    project: str
    region: str
    bucket_uri: str
    dataset_manifest: str
    model_dir: str
    executor_image: str = DEFAULT_EXECUTOR_IMAGE
    machine_type: str = "n1-standard-4"
    replica_count: int = 1
    accelerator_type: str | None = None
    accelerator_count: int = 0

    @property
    def package_uri(self) -> str:
        return f"{self.bucket_uri.rstrip('/')}/trainer.tar.gz"

    @property
    def display_name(self) -> str:
        return f"landmarkers-training-{secrets.token_hex(4)}"

    @property
    def arguments(self) -> list[str]:
        return [
            f"--dataset-manifest={self.dataset_manifest}",
            f"--model-dir={self.model_dir}",
        ]


class VertexClient(Protocol):
    """Minimal boundary for submission tests and the Vertex SDK adapter."""

    def submit(
        self,
        *,
        config: VertexJobConfig,
        display_name: str,
        package_uri: str,
        python_module: str,
        arguments: list[str],
    ) -> str: ...


class AiplatformVertexClient:
    """Adapter that follows the CustomPythonPackageTrainingJob reference flow."""

    def __init__(self, aiplatform_module: Any | None = None) -> None:
        self._aiplatform_module = aiplatform_module

    def submit(
        self,
        *,
        config: VertexJobConfig,
        display_name: str,
        package_uri: str,
        python_module: str,
        arguments: list[str],
    ) -> str:
        aiplatform = self._aiplatform_module
        if aiplatform is None:
            from google.cloud import aiplatform

        aiplatform.init(
            project=config.project,
            location=config.region,
            staging_bucket=config.bucket_uri,
        )
        job = aiplatform.CustomPythonPackageTrainingJob(
            display_name=display_name,
            python_package_gcs_uri=package_uri,
            python_module_name=python_module,
            container_uri=config.executor_image,
            project=config.project,
        )
        run_options: dict[str, Any] = {
            "model_display_name": None,
            "args": arguments,
            "replica_count": config.replica_count,
            "machine_type": config.machine_type,
            "base_output_dir": config.model_dir,
            "sync": False,
        }
        if config.accelerator_type:
            run_options["accelerator_type"] = config.accelerator_type
            run_options["accelerator_count"] = config.accelerator_count
        job.run(**run_options)
        return job.resource_name


def submit_training_job(client: VertexClient, config: VertexJobConfig) -> str:
    """Submit the same package/module shape used by the reference project."""
    return client.submit(
        config=config,
        display_name=config.display_name,
        package_uri=config.package_uri,
        python_module="trainer.task",
        arguments=config.arguments,
    )


def environment_config() -> VertexJobConfig:
    """Read the custom-job settings used by the reference CLI from the environment."""
    return VertexJobConfig(
        project=_required_environment("GCP_PROJECT"),
        region=_required_environment("GCP_REGION"),
        bucket_uri=_required_environment("GCS_BUCKET_URI"),
        dataset_manifest=_required_environment("DATASET_MANIFEST_URI"),
        model_dir=_required_environment("MODEL_DIR"),
        executor_image=os.getenv("EXECUTOR_IMAGE_URI", DEFAULT_EXECUTOR_IMAGE),
        machine_type=os.getenv("MACHINE_TYPE", "n1-standard-4"),
        replica_count=int(os.getenv("REPLICA_COUNT", "1")),
        accelerator_type=os.getenv("ACCELERATOR_TYPE"),
        accelerator_count=int(os.getenv("ACCELERATOR_COUNT", "0")),
    )


def main() -> None:
    config = environment_config()
    print(config.package_uri)
    print(config.executor_image)
    print(submit_training_job(AiplatformVertexClient(), config))


if __name__ == "__main__":
    main()
