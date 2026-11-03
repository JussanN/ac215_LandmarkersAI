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

    if args.command == "preprocess":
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
        )

    elif args.command == "evaluate":
        evaluate(
            model_dir=args.model_dir,
            evaluation_dir=args.evaluation_dir,
            output_path=args.output,
        )


if __name__ == "__main__":
    main()