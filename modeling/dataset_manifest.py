"""Read and verify the manifest that accompanies generated model datasets."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


REQUIRED_OUTPUTS = {"train", "validation", "test"}


def sha256_file(path: Path) -> str:
    """Return a streaming SHA-256 checksum for one file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_dataset_csv(path: Path, output: dict, split: str) -> None:
    """Verify the manifest's CSV schema and row count as well as its hash."""
    columns = output["columns"]
    rows = output["rows"]
    if not isinstance(columns, list) or not all(isinstance(column, str) for column in columns):
        raise ValueError(f"Dataset manifest has invalid {split} columns")
    if not isinstance(rows, int) or rows < 0:
        raise ValueError(f"Dataset manifest has invalid {split} row count")
    with Path(path).open(newline="") as source:
        reader = csv.reader(source)
        try:
            header = next(reader)
        except StopIteration as error:
            raise ValueError(f"Dataset CSV is empty: {path}") from error
        if header != columns:
            raise ValueError(f"Dataset header does not match manifest: {path}")
        actual_rows = sum(1 for _ in reader)
    if actual_rows != rows:
        raise ValueError(f"Dataset row count does not match manifest: {path}")


def load_dataset_manifest(path: Path) -> dict:
    """Load a manifest and verify its generated CSVs before training reads them."""
    path = Path(path)
    try:
        manifest = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot load dataset manifest: {path}") from error
    if not isinstance(manifest, dict) or set(manifest.get("outputs", {})) != REQUIRED_OUTPUTS:
        raise ValueError("Dataset manifest must describe train, validation, and test outputs")
    for split, output in manifest["outputs"].items():
        if not isinstance(output, dict) or set(output) != {"path", "sha256", "rows", "columns"}:
            raise ValueError(f"Dataset manifest has an invalid {split} output record")
        relative_path = Path(output["path"])
        if relative_path.name != output["path"]:
            raise ValueError("Dataset manifest output paths must be filenames")
        dataset = path.parent / relative_path
        if not dataset.is_file():
            raise ValueError(f"Dataset manifest output is missing: {dataset}")
        if sha256_file(dataset) != output["sha256"]:
            raise ValueError(f"Dataset checksum does not match manifest: {dataset}")
        validate_dataset_csv(dataset, output, split)
    required = {"git_commit", "source", "dataset_preparation", "outputs"}
    if not required <= set(manifest):
        raise ValueError("Dataset manifest is missing lineage fields")
    return manifest


def manifest_dataset_paths(manifest_path: Path) -> dict[str, Path]:
    """Resolve verified split paths into the names expected by model training."""
    manifest = load_dataset_manifest(manifest_path)
    root = Path(manifest_path).parent
    return {
        "train": root / manifest["outputs"]["train"]["path"],
        "validation": root / manifest["outputs"]["validation"]["path"],
        "development_test": root / manifest["outputs"]["test"]["path"],
    }
