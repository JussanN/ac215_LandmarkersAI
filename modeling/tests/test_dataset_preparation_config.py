"""Tests for the narrow dataset-preparation configuration."""

import json
from pathlib import Path

import pytest

from modeling.dataset_preparation_config import load_dataset_preparation_config


def test_default_dataset_preparation_config_is_separate_from_training_settings():
    config = load_dataset_preparation_config()

    assert config.output_filenames == {
        "TRAIN": "train.csv",
        "VALIDATION": "validation.csv",
        "TEST": "test.csv",
    }
    assert config.sort_by == ("audit_received_date", "audit_docket")
    assert config.random_seed == 42


def test_dataset_preparation_config_rejects_unrelated_settings(tmp_path: Path):
    config = {
        "random_seed": 42,
        "splits": {
            "train_start": "2019-01-01",
            "validation_start": "2024-01-01",
            "test_start": "2025-01-01",
            "test_end": "2026-01-01",
        },
        "output": {
            "train_filename": "train.csv",
            "validation_filename": "validation.csv",
            "test_filename": "test.csv",
            "sort_by": ["audit_received_date", "audit_docket"],
        },
        "catboost_search": [],
    }
    path = tmp_path / "dataset_config.json"
    path.write_text(json.dumps(config))

    with pytest.raises(ValueError, match="exactly"):
        load_dataset_preparation_config(path)
