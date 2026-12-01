"""Submit the packaged LandmarkersAI trainer as a Vertex custom Python job."""

from __future__ import annotations

from dataclasses import dataclass
import argparse
import os
import secrets
import subprocess
from typing import Any, Protocol

DEFAULT_EXECUTOR_IMAGE = "us-docker.pkg.dev/vertex-ai/training/tf-cpu.2-17.py310:latest"


def _required_environment(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Set {name}")
    return value


def git_trainer_version() -> str:
    """Return the source commit used to build the trainer archive."""
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"
    return os.getenv("TRAINER_VERSION", f"git-{commit}")


@dataclass(frozen=True)
class VertexJobConfig:
    """Configuration for one LandmarkersAI packaged training job."""

    project: str
    region: str
    trainer_package_uri: str
    dataset_uri: str
    model_output_uri: str
    trainer_version: str
    run_id: str
    staging_bucket: str
    config_path: str = "modeling/pathway_model_config.json"
    executor_image: str = DEFAULT_EXECUTOR_IMAGE
    machine_type: str = "n1-standard-4"
    replica_count: int = 1

    @property
    def package_uri(self) -> str:
        return self.trainer_package_uri

    @property
    def display_name(self) -> str:
        return f"landmarkers-training-{self.run_id}-{secrets.token_hex(4)}"

    @property
    def model_uri(self) -> str:
        return f"{self.model_output_uri.rstrip('/')}/model/"

    @property
    def evaluation_uri(self) -> str:
        return f"{self.model_output_uri.rstrip('/')}/evaluation/"

    @property
    def metadata_uri(self) -> str:
        return f"{self.model_output_uri.rstrip('/')}/run_metadata.json"

    @property
    def arguments(self) -> list[str]:
        return [
            f"--dataset-uri={self.dataset_uri}",
            f"--model-dir={self.model_uri}",
            f"--evaluation-dir={self.evaluation_uri}",
            f"--run-metadata-uri={self.metadata_uri}",
            f"--trainer-version={self.trainer_version}",
            f"--run-id={self.run_id}",
            f"--project={self.project}",
            f"--config={self.config_path}",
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
    """Adapter following the reference CustomPythonPackageTrainingJob flow."""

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
            staging_bucket=config.staging_bucket,
        )
        job = aiplatform.CustomPythonPackageTrainingJob(
            display_name=display_name,
            python_package_gcs_uri=package_uri,
            python_module_name=python_module,
            container_uri=config.executor_image,
            project=config.project,
        )
        job.run(
            args=arguments,
            replica_count=config.replica_count,
            machine_type=config.machine_type,
            base_output_dir=config.model_output_uri,
            sync=True,
            service_account="ml-workflow@apcomp-215-508000.iam.gserviceaccount.com",
        )
        return job.resource_name


def submit_training_job(client: VertexClient, config: VertexJobConfig) -> str:
    """Submit the packaged trainer with the reference module entry point."""
    return client.submit(
        config=config,
        display_name=config.display_name,
        package_uri=config.package_uri,
        python_module="trainer.task",
        arguments=config.arguments,
    )


def environment_config() -> VertexJobConfig:
    """Read canonical Phase 1 settings for a local ADC-backed submission."""
    return VertexJobConfig(
        project=_required_environment("GCP_PROJECT"),
        region=_required_environment("GCP_REGION"),
        trainer_package_uri=_required_environment("TRAINER_PACKAGE_URI"),
        dataset_uri=_required_environment("DATASET_URI"),
        model_output_uri=_required_environment("MODEL_OUTPUT_URI"),
        trainer_version=os.getenv("TRAINER_VERSION", "current"),
        run_id=os.getenv("RUN_ID", secrets.token_hex(8)),
        staging_bucket=_required_environment("GCS_DATA_BUCKET"),
        executor_image=os.getenv("EXECUTOR_IMAGE_URI", DEFAULT_EXECUTOR_IMAGE),
        machine_type=os.getenv("MACHINE_TYPE", "n1-standard-4"),
        replica_count=int(os.getenv("REPLICA_COUNT", "1")),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=["submit"], default="submit")
    parser.add_argument("--project")
    parser.add_argument("--region")
    parser.add_argument("--trainer-package-uri")
    parser.add_argument("--dataset-uri")
    parser.add_argument("--model-output-uri")
    parser.add_argument("--trainer-version")
    parser.add_argument("--run-id")
    parser.add_argument("--staging-bucket")
    parser.add_argument("--config")
    args = parser.parse_args()
    if any(
        value is not None
        for value in (
            args.project,
            args.region,
            args.trainer_package_uri,
            args.dataset_uri,
            args.model_output_uri,
            args.trainer_version,
            args.run_id,
            args.staging_bucket,
            args.config,
        )
    ):
        missing = [
            name
            for name, value in {
                "project": args.project,
                "region": args.region,
                "trainer-package-uri": args.trainer_package_uri,
                "dataset-uri": args.dataset_uri,
                "model-output-uri": args.model_output_uri,
                "staging-bucket": args.staging_bucket,
            }.items()
            if not value
        ]
        if missing:
            parser.error("Missing required arguments: " + ", ".join(missing))
        config = VertexJobConfig(
            project=args.project,
            region=args.region,
            trainer_package_uri=args.trainer_package_uri,
            dataset_uri=args.dataset_uri,
            model_output_uri=args.model_output_uri,
            trainer_version=args.trainer_version or git_trainer_version(),
            run_id=args.run_id or secrets.token_hex(8),
            staging_bucket=args.staging_bucket,
            config_path=args.config or "modeling/pathway_model_config.json",
        )
    else:
        config = environment_config()
    print(submit_training_job(AiplatformVertexClient(), config))


if __name__ == "__main__":
    main()
