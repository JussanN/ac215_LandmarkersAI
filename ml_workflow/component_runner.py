"""Commands executed inside the Vertex Pipeline containers."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from google.cloud import storage


def download_gcs_file(uri: str, destination: Path) -> None:
    """Download one GCS object to the local container filesystem."""
    parsed = urlparse(uri)

    client = storage.Client()
    bucket = client.bucket(parsed.netloc)
    blob = bucket.blob(parsed.path.lstrip("/"))

    destination.parent.mkdir(parents=True, exist_ok=True)
    blob.download_to_filename(destination)

    print(f"Downloaded {uri} to {destination}")


def run_command(command: list[str], working_directory: Path) -> None:
    """Run an existing project command and stop if it fails."""
    print("Running:", " ".join(command))

    subprocess.run(
        command,
        cwd=working_directory,
        check=True,
    )


def preprocess(
    prepared_permits_uri: str,
    output_dir: Path,
) -> None:
    """
    Download prepared permits and create the modeling dataset.

    Steps:
    1. Download the prepared permit CSV from GCS.
    2. Run prepare_datasets.py.
    3. Copy the generated splits to the location expected
       by feature_selection.py.
    4. Run feature selection.
    """
    repository_root = Path("/app")

    prepared_permits = (
        repository_root
        / "data"
        / "datasets"
        / "prepared"
        / "lpc_permits.csv"
    )

    # Download the prepared permit data from GCS.
    download_gcs_file(
        prepared_permits_uri,
        prepared_permits,
    )

    # Create the pipeline output directory.
    output_dir.mkdir(parents=True, exist_ok=True)

    # First create train.csv, validation.csv, test.csv,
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

    # feature_selection.py currently expects the split files
    # in data/datasets/modeling/.
    modeling_dir = (
        repository_root
        / "data"
        / "datasets"
        / "modeling"
    )
    modeling_dir.mkdir(parents=True, exist_ok=True)

    # Copy the generated splits to that expected location.
    for filename in (
        "train.csv",
        "validation.csv",
        "test.csv",
    ):
        shutil.copy2(
            output_dir / filename,
            modeling_dir / filename,
        )

    # Now feature selection can read the generated splits.
    run_command(
        [
            sys.executable,
            "-m",
            "modeling.feature_selection",
        ],
        repository_root,
    )

    print(f"Prepared dataset written to {output_dir}")


def evaluate(
    model_directory: Path,
    output_path: Path,
) -> None:
    """
    Create a simple evaluation report.

    The training code already creates evaluation artifacts.
    This step collects them into one JSON report.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    summary_path = model_directory / "evaluation_summary.json"

    if summary_path.exists():
        report = json.loads(summary_path.read_text())
    else:
        report = {
            "status": "completed",
            "files": sorted(
                file.name
                for file in model_directory.rglob("*")
                if file.is_file()
            ),
        }

    output_path.write_text(
        json.dumps(report, indent=2) + "\n"
    )

    print(f"Evaluation report written to {output_path}")


def main() -> None:
    """Select which pipeline command to execute."""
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
        "--output-dir",
        required=True,
        type=Path,
    )

    evaluate_parser = subcommands.add_parser("evaluate")
    evaluate_parser.add_argument(
        "--model-directory",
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
            output_dir=args.output_dir,
        )

    elif args.command == "evaluate":
        evaluate(
            model_directory=args.model_directory,
            output_path=args.output,
        )


if __name__ == "__main__":
    main()