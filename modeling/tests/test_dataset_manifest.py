"""Tests for manifest-aware model input loading."""

import json
from pathlib import Path
import sys

import pandas as pd
import pytest

from modeling.dataset_manifest import sha256_file
from modeling.train_pathway_model import (
    apply_manifest_periods,
    load_data,
    load_config,
    main,
    run_all,
)


def write_manifest(tmp_path: Path) -> Path:
    outputs = {}
    for name in ("train", "validation", "test"):
        csv_path = tmp_path / f"{name}.csv"
        pd.DataFrame({"review_type": ["STAFF"], "audit_received_date": ["2024-01-01"]}).to_csv(
            csv_path,
            index=False,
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


def update_manifest_checksum(manifest_path: Path, dataset_name: str) -> None:
    manifest = json.loads(manifest_path.read_text())
    dataset = manifest_path.parent / f"{dataset_name}.csv"
    manifest["outputs"][dataset_name]["sha256"] = sha256_file(dataset)
    manifest_path.write_text(json.dumps(manifest))


def test_training_rejects_manifest_with_wrong_csv_header(tmp_path: Path):
    manifest_path = write_manifest(tmp_path)
    (tmp_path / "train.csv").write_text("unexpected_column\nvalue\n")
    update_manifest_checksum(manifest_path, "train")

    with pytest.raises(ValueError, match="header"):
        load_data(load_config(), manifest_path)


def test_training_rejects_manifest_with_wrong_csv_row_count(tmp_path: Path):
    manifest_path = write_manifest(tmp_path)
    with (tmp_path / "train.csv").open("a") as output:
        output.write("STAFF,2024-01-02\n")
    update_manifest_checksum(manifest_path, "train")

    with pytest.raises(ValueError, match="row count"):
        load_data(load_config(), manifest_path)


def test_fixed_input_paths_require_explicit_legacy_opt_in(tmp_path: Path):
    config = {"data_directory": tmp_path}
    for name in ("train.csv", "validation.csv", "test.csv"):
        (tmp_path / name).write_text("review_type\nSTAFF\n")

    with pytest.raises(ValueError, match="requires a dataset manifest"):
        load_data(config)
    with pytest.warns(DeprecationWarning, match="temporary legacy path"):
        data = load_data(config, allow_legacy_input=True)

    assert set(data) == {"train", "validation", "development_test"}


def test_run_all_requires_manifest_before_initializing_tracking():
    with pytest.raises(ValueError, match="requires a dataset manifest"):
        run_all()


def test_training_cli_requires_manifest_unless_legacy_flag(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sys, "argv", ["train_pathway_model.py", "all"])

    with pytest.raises(SystemExit, match="requires --dataset-manifest"):
        main()
