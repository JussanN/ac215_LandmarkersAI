"""Tests for manifest-aware model input loading."""

import json
from pathlib import Path

import pandas as pd
import pytest

from modeling.dataset_manifest import sha256_file
from modeling.train_pathway_model import (
    apply_manifest_periods,
    load_data,
    load_config,
)


def write_manifest(tmp_path: Path) -> Path:
    outputs = {}
    for name in ("train", "validation", "test"):
        csv_path = tmp_path / f"{name}.csv"
        pd.DataFrame({"review_type": ["STAFF"], "audit_received_date": ["2024-01-01"]}).to_csv(
            csv_path, index=False,
        )
        outputs[name] = {
            "path": csv_path.name,
            "sha256": sha256_file(csv_path),
            "rows": 1,
            "columns": ["review_type", "audit_received_date"],
        }
    manifest = {
        "git_commit": "test",
        "source": {"prepared_permits": {"path": "prepared.csv", "dvc_hash": "hash"}},
        "dataset_preparation": {
            "resolved_config": {
                "splits": {
                    "train_start": "2019-01-01",
                    "validation_start": "2024-01-01",
                    "test_start": "2025-01-01",
                    "test_end": "2026-01-01",
                },
            },
        },
        "outputs": outputs,
    }
    path = tmp_path / "dataset_manifest.json"
    path.write_text(json.dumps(manifest))
    return path


def test_training_uses_verified_manifest_paths_and_periods(tmp_path: Path):
    manifest_path = write_manifest(tmp_path)

    data = load_data(load_config(), manifest_path)
    config = apply_manifest_periods(load_config(), json.loads(manifest_path.read_text()))

    assert set(data) == {"train", "validation", "development_test"}
    assert config["periods"]["development_test"] == ["2025-01-01", "2026-01-01"]


def test_training_rejects_dataset_changed_after_manifest(tmp_path: Path):
    manifest_path = write_manifest(tmp_path)
    (tmp_path / "train.csv").write_text("modified after manifest\n")

    with pytest.raises(ValueError, match="checksum"):
        load_data(load_config(), manifest_path)
