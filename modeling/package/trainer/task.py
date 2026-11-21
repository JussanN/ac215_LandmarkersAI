"""Execute the existing LandmarkersAI model trainer as a package task."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse


WANDB_SECRET_ID = "wandb-api-key"


def arguments() -> argparse.Namespace:
    """Read the explicit inputs used by one packaged training task."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-manifest", type=Path)
    parser.add_argument("--dataset-uri")
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--evaluation-dir")
    parser.add_argument("--run-metadata-uri")
    parser.add_argument("--trainer-version")
    parser.add_argument("--run-id")
    parser.add_argument("--project")
    parser.add_argument("--config", type=Path)
    return parser.parse_args()


def run_existing_training(
    dataset_manifest: Path, model_directory: Path, config_path: Path | None,
) -> Path:
    """Delegate to the current trainer instead of reimplementing model behavior."""
    from modeling.train_pathway_model import DEFAULT_CONFIG, run_all

    model_directory = Path(model_directory)
    return run_all(
        config_path or DEFAULT_CONFIG,
        dataset_manifest,
        model_directory=model_directory,
        evaluation_directory=model_directory.parent / "evaluation",
    )


def parse_gcs_uri(uri: str) -> tuple[str, str]:
    """Return a GCS bucket and object path."""
    parsed = urlparse(uri)
    if parsed.scheme != "gs" or not parsed.netloc:
        raise ValueError(f"Expected a gs:// URI, received: {uri}")
    return parsed.netloc, parsed.path.lstrip("/")


def storage_client():
    """Create the ADC-backed storage client only when cloud execution starts."""
    from google.cloud import storage

    return storage.Client()


def configure_wandb(project_id: str | None = None) -> None:
    """Load the W&B key from Secret Manager for cloud training."""
    if os.getenv("WANDB_API_KEY"):
        return

    import google.auth
    from google.cloud import secretmanager

    credentials, detected_project = google.auth.default()
    project = (
        project_id
        or os.getenv("GCP_PROJECT")
        or os.getenv("GOOGLE_CLOUD_PROJECT")
        or detected_project
    )
    if not project:
        raise RuntimeError(
            "Cannot load the W&B API key: no Google Cloud project is configured."
        )

    secret_id = os.getenv("WANDB_SECRET_ID", WANDB_SECRET_ID)
    secret_name = f"projects/{project}/secrets/{secret_id}/versions/latest"
    if hasattr(credentials, "with_quota_project"):
        credentials = credentials.with_quota_project(project)
    client = secretmanager.SecretManagerServiceClient(credentials=credentials)
    response = client.access_secret_version(request={"name": secret_name})
    api_key = response.payload.data.decode("utf-8").strip()
    if not api_key:
        raise RuntimeError(f"Secret Manager secret {secret_id!r} is empty.")
    os.environ["WANDB_API_KEY"] = api_key


def resolve_config_path(config_path: Path | None) -> Path | None:
    """Resolve a config path from the worker directory or this package."""
    if config_path is None or config_path.is_absolute():
        return config_path
    if config_path.exists():
        return config_path

    package_config = Path(__file__).resolve().parents[1] / config_path
    if package_config.exists():
        return package_config
    return config_path


def download_object(uri: str, destination: Path) -> None:
    """Download one GCS object to a local path."""
    bucket_name, object_name = parse_gcs_uri(uri)
    destination.parent.mkdir(parents=True, exist_ok=True)
    storage_client().bucket(bucket_name).blob(object_name).download_to_filename(destination)


def dataset_object_uri(dataset_uri: str, object_name: str) -> str:
    """Join a dataset prefix and object name without introducing double slashes."""
    return f"{dataset_uri.rstrip('/')}/{object_name.lstrip('/')}"


def upload_directory(directory: Path, prefix_uri: str) -> None:
    """Upload every file in a local output directory to a GCS prefix."""
    bucket_name, prefix = parse_gcs_uri(prefix_uri)
    prefix = prefix.rstrip("/")
    bucket = storage_client().bucket(bucket_name)
    for source in sorted(Path(directory).rglob("*")):
        if source.is_file():
            relative = source.relative_to(directory).as_posix()
            bucket.blob(f"{prefix}/{relative}").upload_from_filename(source)


def upload_file(source: Path, uri: str) -> None:
    """Upload one local file to one exact GCS URI."""
    bucket_name, object_name = parse_gcs_uri(uri)
    storage_client().bucket(bucket_name).blob(object_name).upload_from_filename(source)


def download_dataset(dataset_uri: str, destination: Path) -> Path:
    """Download and manifest-validate one GCS dataset into local temporary storage."""
    from modeling.dataset_manifest import load_dataset_manifest

    destination.mkdir(parents=True, exist_ok=True)
    manifest_path = destination / "dataset_manifest.json"
    download_object(dataset_object_uri(dataset_uri, "dataset_manifest.json"), manifest_path)
    manifest = json.loads(manifest_path.read_text())
    for output in manifest["outputs"].values():
        name = output["path"]
        download_object(dataset_object_uri(dataset_uri, name), destination / name)
    load_dataset_manifest(manifest_path)
    return manifest_path


def run_cloud_training(
    dataset_uri: str,
    model_output_uri: str,
    evaluation_output_uri: str,
    run_metadata_uri: str,
    trainer_version: str,
    run_id: str,
    project_id: str | None,
    config_path: Path | None,
) -> None:
    """Download, validate, train locally, and upload all Vertex job outputs."""
    from modeling.train_pathway_model import (
        DEFAULT_CONFIG,
        apply_manifest_periods,
        load_config,
        load_data,
        run_all,
        validate_temporal_data,
    )

    with tempfile.TemporaryDirectory(prefix="landmarkers-training-") as temporary:
        work = Path(temporary)
        configure_wandb(project_id)
        manifest_path = download_dataset(dataset_uri, work / "dataset")
        manifest = json.loads(manifest_path.read_text())
        resolved_config = resolve_config_path(config_path)
        config = load_config(resolved_config or DEFAULT_CONFIG)
        config = apply_manifest_periods(config, manifest)
        data = load_data(config, manifest_path)
        validate_temporal_data(data, config)

        model_dir = work / "model"
        evaluation_dir = work / "evaluation"
        run_all(
            resolved_config or DEFAULT_CONFIG,
            manifest_path,
            model_directory=model_dir,
            evaluation_directory=evaluation_dir,
        )

        upload_directory(model_dir, model_output_uri)
        upload_directory(evaluation_dir, evaluation_output_uri)
        metadata = {
            "run_id": run_id,
            "trainer_version": trainer_version,
            "dataset_uri": dataset_uri,
            "dataset_manifest_git_commit": manifest.get("git_commit"),
            "dataset_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "model_output_uri": model_output_uri,
            "evaluation_output_uri": evaluation_output_uri,
            "vertex_job_id": os.getenv("CLOUD_ML_JOB_ID"),
            "model_config": str(config_path or DEFAULT_CONFIG),
        }
        metadata_path = work / "run_metadata.json"
        metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
        upload_file(metadata_path, run_metadata_uri)


def main() -> None:
    """Run the packaged task with the same manifest-aware training implementation."""
    args = arguments()
    if args.dataset_uri:
        required = {
            "--evaluation-dir": args.evaluation_dir,
            "--run-metadata-uri": args.run_metadata_uri,
            "--trainer-version": args.trainer_version,
            "--run-id": args.run_id,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError("Missing required Vertex arguments: " + ", ".join(missing))
        run_cloud_training(
            dataset_uri=args.dataset_uri,
            model_output_uri=args.model_dir,
            evaluation_output_uri=args.evaluation_dir,
            run_metadata_uri=args.run_metadata_uri,
            trainer_version=args.trainer_version,
            run_id=args.run_id,
            project_id=args.project,
            config_path=args.config,
        )
        return

    if not args.dataset_manifest:
        raise ValueError("Provide --dataset-uri for Vertex execution")
    bundle = run_existing_training(args.dataset_manifest, Path(args.model_dir), args.config)
    print(f"Packaged model: {bundle}")


if __name__ == "__main__":
    main()
