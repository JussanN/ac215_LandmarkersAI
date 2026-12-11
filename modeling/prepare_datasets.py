"""Create reproducible CatBoost dataset splits from prepared DVC data."""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
import re
import subprocess
from pathlib import Path

import pandas as pd

from data.preparation.build_model_dataset import PREPARED, build_model_datasets
from data.preparation.modeling_policy import SplitDates

from .dataset_manifest import sha256_file
from .dataset_preparation_config import DEFAULT_CONFIG, load_dataset_preparation_config
from .retraining_schedule import rolling_splits


ROOT = Path(__file__).resolve().parents[1]


def git_commit() -> str:
    """Return the checked-out commit when Git is available to this runtime."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
    except OSError:
        return os.getenv("GIT_COMMIT", "UNKNOWN")
    return result.stdout.strip() if result.returncode == 0 else os.getenv("GIT_COMMIT", "UNKNOWN")


def dvc_hash(path: Path) -> str | None:
    """Read the current DVC hash from the nearby pointer file when available."""
    pointer = Path(f"{path}.dvc")
    if not pointer.is_file():
        return None
    match = re.search(r"^\s*-\s+md5:\s*(\S+)", pointer.read_text(), flags=re.MULTILINE)
    return match.group(1) if match else None


def relative_to_root(path: Path) -> str:
    """Prefer stable repository-relative lineage paths."""
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(Path(path).resolve())


def prepare_datasets(
    output_dir: Path,
    *,
    config_path: Path = DEFAULT_CONFIG,
    prepared_permits: Path = PREPARED,
    as_of_date: date | None = None,
) -> Path:
    """Write deterministic dataset CSVs and their manifest to an output directory."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    config = load_dataset_preparation_config(config_path)
    outputs = {split: output_dir / filename for split, filename in config.output_filenames.items()}
    splits = (
        rolling_splits(as_of_date)
        if as_of_date
        else SplitDates(
            train_start=config.train_start,
            validation_start=config.validation_start,
            test_start=config.test_start,
            test_end=config.test_end,
        )
    )
    summary = build_model_datasets(
        prepared_permits,
        outputs,
        splits,
        sort_by=config.sort_by,
    )
    manifest = {
        "git_commit": git_commit(),
        "source": {
            "prepared_permits": {
                "path": relative_to_root(prepared_permits),
                "dvc_hash": dvc_hash(prepared_permits),
            },
        },
        "dataset_preparation": {
            "config_path": relative_to_root(config_path),
            "resolved_config": {
                **config.to_dict(),
                "splits": {
                    "train_start": splits.train_start.isoformat(),
                    "validation_start": splits.validation_start.isoformat(),
                    "test_start": splits.test_start.isoformat(),
                    "test_end": splits.test_end.isoformat(),
                },
            },
            "builder": "data.preparation.build_model_dataset.build_model_datasets",
        },
        "outputs": {},
    }
    split_names = {"TRAIN": "train", "VALIDATION": "validation", "TEST": "test"}
    for builder_name, manifest_name in split_names.items():
        output = outputs[builder_name]
        manifest["outputs"][manifest_name] = {
            "path": output.name,
            "sha256": sha256_file(output),
            "rows": summary.split_rows[builder_name],
            "columns": pd.read_csv(output, nrows=0).columns.tolist(),
        }
    manifest_path = output_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest_path


def arguments() -> argparse.Namespace:
    """Read the local preparation command's explicit output settings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--as-of-date", type=date.fromisoformat)
    return parser.parse_args()


def main() -> None:
    """Prepare datasets from the currently checked-out prepared DVC input."""
    args = arguments()
    manifest = prepare_datasets(args.output_dir, config_path=args.config, as_of_date=args.as_of_date)
    print(f"Dataset manifest: {manifest}")


if __name__ == "__main__":
    main()
