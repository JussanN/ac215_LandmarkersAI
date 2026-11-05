"""Commands executed inside Vertex AI Pipeline containers."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from google.cloud import storage


def get_repository_root() -> Path:
    """Return /app in Docker or the repository root during local testing."""
    return Path(
        os.getenv(
            "REPOSITORY_ROOT",
            Path(__file__).resolve().parents[1],
        )
    )


def download_gcs_file(uri: str, destination: Path) -> None:
    """Download one GCS object to the local container filesystem."""
    parsed = urlparse(uri)

    if parsed.scheme != "gs":
        raise ValueError(f"Expected a gs:// URI, received: {uri}")

    client = storage.Client()
    bucket = client.bucket(parsed.netloc)
    blob = bucket.blob(parsed.path.lstrip("/"))

    destination.parent.mkdir(parents=True, exist_ok=True)
    blob.download_to_filename(destination)

    print(f"Downloaded {uri} to {destination}")


def parse_gcs_uri(uri: str) -> tuple[str, str]:
    """Return the bucket and object prefix from a GCS URI."""
    parsed = urlparse(uri)
    if parsed.scheme != "gs" or not parsed.netloc:
        raise ValueError(f"Expected a gs:// URI, received: {uri}")
    return parsed.netloc, parsed.path.strip("/")


def upload_file(uri: str, source: Path) -> None:
    """Upload one local file to a GCS object URI using ADC."""
    bucket_name, object_name = parse_gcs_uri(uri)
    if not object_name:
        raise ValueError(f"GCS object URI must include an object name: {uri}")
    storage.Client().bucket(bucket_name).blob(object_name).upload_from_filename(source)


def upload_directory(directory: Path, prefix_uri: str) -> None:
    """Upload one flat dataset directory without overwriting an existing prefix."""
    bucket_name, prefix = parse_gcs_uri(prefix_uri)
    bucket = storage.Client().bucket(bucket_name)
    prefix = prefix.rstrip("/")
    existing = next(bucket.list_blobs(prefix=f"{prefix}/"), None)
    if existing is not None:
        raise FileExistsError(
            f"Dataset destination already contains objects: {prefix_uri}"
        )
    for source in sorted(Path(directory).iterdir()):
        if source.is_file():
            bucket.blob(f"{prefix}/{source.name}").upload_from_filename(source)


def prepare_data(
    raw_output_uri: str,
    prepared_output_uri: str,
    prepared_permits_output: Path,
    prepared_buildings_output: Path,
) -> None:
    """Run LandmarkersAI preparation and publish prepared source files."""
    prepared_permits_output.parent.mkdir(parents=True, exist_ok=True)
    prepared_buildings_output.parent.mkdir(parents=True, exist_ok=True)
    repository_root = get_repository_root()
    raw_dir = repository_root / "data" / "datasets" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    run_command([sys.executable, "-m", "data.ingestion.run_ingestion"], repository_root)
    run_command([sys.executable, "-m", "data.preparation.prepare_permits"], repository_root)
    run_command([sys.executable, "-m", "data.preparation.prepare_buildings"], repository_root)

    raw_prefix = raw_output_uri.rstrip("/")
    prepared_dir = repository_root / "data" / "datasets" / "prepared"
    upload_file(f"{raw_prefix}/lpc_permits.csv", raw_dir / "lpc_permits.csv")
    upload_file(f"{raw_prefix}/lpc_buildings.csv", raw_dir / "lpc_buildings.csv")
    permits = prepared_dir / "lpc_permits.csv"
    buildings = prepared_dir / "lpc_buildings.csv"
    prepared_prefix = prepared_output_uri.rstrip("/")
    upload_file(f"{prepared_prefix}/lpc_permits.csv", permits)
    upload_file(f"{prepared_prefix}/lpc_buildings.csv", buildings)
    prepared_permits_output.write_text(f"{prepared_prefix}/lpc_permits.csv\n")
    prepared_buildings_output.write_text(f"{prepared_prefix}/lpc_buildings.csv\n")


def process_data(
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
    dataset_uri: str,
    output_dir: Path,
    dataset_uri_output: Path,
) -> None:
    """Create, validate, and publish one immutable temporal dataset version."""
    dataset_uri_output.parent.mkdir(parents=True, exist_ok=True)
    repository_root = get_repository_root()
    prepared_dir = repository_root / "data" / "datasets" / "prepared"
    prepared_dir.mkdir(parents=True, exist_ok=True)
    download_gcs_file(prepared_permits_uri, prepared_dir / "lpc_permits.csv")
    download_gcs_file(prepared_buildings_uri, prepared_dir / "lpc_buildings.csv")
    output_dir.mkdir(parents=True, exist_ok=True)

    run_command(
        [sys.executable, "-m", "modeling.prepare_datasets", "--output-dir", str(output_dir)],
        repository_root,
    )
    modeling_dir = repository_root / "data" / "datasets" / "modeling"
    modeling_dir.mkdir(parents=True, exist_ok=True)
    for filename in ("train.csv", "validation.csv", "test.csv"):
        shutil.copy2(output_dir / filename, modeling_dir / filename)
    run_command([sys.executable, "-m", "modeling.feature_selection"], repository_root)
    recommendations = repository_root / "artifacts" / "feature_selection" / "final_feature_recommendations.csv"
    if not recommendations.is_file():
        raise FileNotFoundError(f"Missing feature recommendations: {recommendations}")
    shutil.copy2(recommendations, output_dir / recommendations.name)

    # Re-validate the complete object set before publication.
    from modeling.dataset_manifest import load_dataset_manifest

    load_dataset_manifest(output_dir / "dataset_manifest.json")
    upload_directory(output_dir, dataset_uri)
    dataset_uri_output.write_text(dataset_uri.rstrip("/") + "/\n")
    print(f"Published immutable training dataset: {dataset_uri}")


def run_command(command: list[str], working_directory: Path) -> None:
    """Run a command and stop the pipeline if it fails."""
    print("Running:", " ".join(command))

    subprocess.run(
        command,
        cwd=working_directory,
        check=True,
    )


def preprocess(
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
    output_dir: Path,
) -> None:
    """Download prepared data and create modeling datasets."""

    repository_root = get_repository_root()

    prepared_dir = (
        repository_root
        / "data"
        / "datasets"
        / "prepared"
    )

    # These are the two inputs required by prepare_datasets.py.
    permits_path = prepared_dir / "lpc_permits.csv"
    buildings_path = prepared_dir / "lpc_buildings.csv"

    prepared_dir.mkdir(parents=True, exist_ok=True)

    # Download both prepared datasets from GCS.
    download_gcs_file(
        prepared_permits_uri,
        permits_path,
    )

    download_gcs_file(
        prepared_buildings_uri,
        buildings_path,
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    # Create train.csv, validation.csv, test.csv,
    # and dataset_manifest.json.
    run_command(
        [
            sys.executable,
            "-m",
            "modeling.prepare_datasets",
            "--output-dir",
            str(output_dir),
        ],
        repository_root,
    )

    # feature_selection.py currently reads from this fixed directory.
    modeling_dir = (
        repository_root
        / "data"
        / "datasets"
        / "modeling"
    )

    modeling_dir.mkdir(parents=True, exist_ok=True)

    # Copy generated splits to the expected location.
    for filename in (
        "train.csv",
        "validation.csv",
        "test.csv",
    ):
        shutil.copy2(
            output_dir / filename,
            modeling_dir / filename,
        )

    # Run the existing feature-selection code.
    run_command(
        [
            sys.executable,
            "-m",
            "modeling.feature_selection",
        ],
        repository_root,
    )

    # Pass feature recommendations between components
    recommendations_source = (
        repository_root
        / "artifacts"
        / "feature_selection"
        / "final_feature_recommendations.csv"
        )

    if not recommendations_source.is_file():
        raise FileNotFoundError(
            f"Missing feature recommendations: "
            f"{recommendations_source}"
        )

    shutil.copy2(
        recommendations_source,
        output_dir / "final_feature_recommendations.csv",
    )

    print(f"Prepared dataset written to {output_dir}")


def train(
    dataset_dir: Path,
    model_dir: Path,
    evaluation_dir: Path,
    dataset_uri: str | None = None,
) -> None:
    """Run the existing LandmarkersAI training pipeline."""

    from modeling.train_pathway_model import (
        DEFAULT_CONFIG,
        run_all,
    )

    dataset_manifest = dataset_dir / "dataset_manifest.json"

    if not dataset_manifest.is_file():
        raise FileNotFoundError(
            f"Missing dataset manifest: {dataset_manifest}"
        )

    model_dir.mkdir(parents=True, exist_ok=True)
    evaluation_dir.mkdir(parents=True, exist_ok=True)

    recommendations_source = (
    dataset_dir / "final_feature_recommendations.csv"
    )

    if not recommendations_source.is_file():
        raise FileNotFoundError(
            "Feature recommendations were not passed "
            "from preprocessing."
        )

    recommendations_destination = (
        get_repository_root()
        / "artifacts"
        / "feature_selection"
        / "final_feature_recommendations.csv"
    )

    recommendations_destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    shutil.copy2(
        recommendations_source,
        recommendations_destination,
    )

    # Disable W&B for the first Vertex test.
    # Set WANDB_MODE=online later if Vertex should log experiments.
    os.environ.setdefault("WANDB_MODE", "disabled")

    # Reuse the existing model-training implementation.
    run_all(
        DEFAULT_CONFIG,
        dataset_manifest,
        model_directory=model_dir,
        evaluation_directory=evaluation_dir,
    )

    print(f"Model written to {model_dir}")
    print(f"Evaluation written to {evaluation_dir}")
    if dataset_uri:
        print(f"Training dataset handoff: {dataset_uri}")


def evaluate(
    model_dir: Path,
    evaluation_dir: Path,
    output_path: Path,
) -> None:
    """Create one JSON report from the training outputs."""

    output_path.parent.mkdir(parents=True, exist_ok=True)

    possible_summary_paths = [
        evaluation_dir / "evaluation_summary.json",
        model_dir / "evaluation_summary.json",
    ]

    summary_path = next(
        (
            path
            for path in possible_summary_paths
            if path.is_file()
        ),
        None,
    )

    if summary_path is not None:
        report = json.loads(summary_path.read_text())
    else:
        report = {
            "status": "completed",
            "model_files": sorted(
                str(path.relative_to(model_dir))
                for path in model_dir.rglob("*")
                if path.is_file()
            ),
            "evaluation_files": sorted(
                str(path.relative_to(evaluation_dir))
                for path in evaluation_dir.rglob("*")
                if path.is_file()
            ),
        }

    output_path.write_text(
        json.dumps(report, indent=2) + "\n"
    )

    print(f"Evaluation report written to {output_path}")


def main() -> None:
    """Select the pipeline step to execute."""

    parser = argparse.ArgumentParser()
    subcommands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    preprocess_parser = subcommands.add_parser("preprocess")
    preprocess_parser.add_argument(
        "--prepared-permits-uri",
        required=True,
    )
    preprocess_parser.add_argument(
        "--prepared-buildings-uri",
        required=True,
    )
    preprocess_parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
    )

    prepare_parser = subcommands.add_parser("prepare")
    prepare_parser.add_argument("--raw-output-uri", required=True)
    prepare_parser.add_argument("--prepared-output-uri", required=True)
    prepare_parser.add_argument("--prepared-permits-output", required=True, type=Path)
    prepare_parser.add_argument("--prepared-buildings-output", required=True, type=Path)

    process_parser = subcommands.add_parser("process")
    process_parser.add_argument("--prepared-permits-uri", required=True)
    process_parser.add_argument("--prepared-buildings-uri", required=True)
    process_parser.add_argument("--dataset-uri", required=True)
    process_parser.add_argument("--output-dir", required=True, type=Path)
    process_parser.add_argument("--dataset-uri-output", required=True, type=Path)

    train_parser = subcommands.add_parser("train")
    train_parser.add_argument(
        "--dataset-dir",
        required=True,
        type=Path,
    )
    train_parser.add_argument(
        "--model-dir",
        required=True,
        type=Path,
    )
    train_parser.add_argument(
        "--evaluation-dir",
        required=True,
        type=Path,
    )
    train_parser.add_argument("--dataset-uri")

    evaluate_parser = subcommands.add_parser("evaluate")
    evaluate_parser.add_argument(
        "--model-dir",
        required=True,
        type=Path,
    )
    evaluate_parser.add_argument(
        "--evaluation-dir",
        required=True,
        type=Path,
    )
    evaluate_parser.add_argument(
        "--output",
        required=True,
        type=Path,
    )

    args = parser.parse_args()

    if args.command == "prepare":
        prepare_data(
            raw_output_uri=args.raw_output_uri,
            prepared_output_uri=args.prepared_output_uri,
            prepared_permits_output=args.prepared_permits_output,
            prepared_buildings_output=args.prepared_buildings_output,
        )

    elif args.command == "process":
        process_data(
            prepared_permits_uri=args.prepared_permits_uri,
            prepared_buildings_uri=args.prepared_buildings_uri,
            dataset_uri=args.dataset_uri,
            output_dir=args.output_dir,
            dataset_uri_output=args.dataset_uri_output,
        )

    elif args.command == "preprocess":
        preprocess(
            prepared_permits_uri=args.prepared_permits_uri,
            prepared_buildings_uri=args.prepared_buildings_uri,
            output_dir=args.output_dir,
        )

    elif args.command == "train":
        train(
            dataset_dir=args.dataset_dir,
            model_dir=args.model_dir,
            evaluation_dir=args.evaluation_dir,
            dataset_uri=args.dataset_uri,
        )

    elif args.command == "evaluate":
        evaluate(
            model_dir=args.model_dir,
            evaluation_dir=args.evaluation_dir,
            output_path=args.output,
        )


if __name__ == "__main__":
    main()
