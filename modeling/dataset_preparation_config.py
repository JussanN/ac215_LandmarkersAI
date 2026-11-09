"""Load the small configuration used to prepare CatBoost datasets."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


DEFAULT_CONFIG = Path(__file__).with_name("dataset_preparation_config.json")
EXPECTED_TOP_LEVEL_KEYS = {"random_seed", "splits", "output"}
EXPECTED_SPLIT_KEYS = {"train_start", "validation_start", "test_start", "test_end"}
EXPECTED_OUTPUT_KEYS = {"train_filename", "validation_filename", "test_filename", "sort_by"}


@dataclass(frozen=True)
class DatasetPreparationConfig:
    """Settings that determine reproducible dataset files, not model training."""

    random_seed: int
    train_start: date
    validation_start: date
    test_start: date
    test_end: date
    train_filename: str
    validation_filename: str
    test_filename: str
    sort_by: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.random_seed, int):
            raise ValueError("random_seed must be an integer")
        if not self.train_start < self.validation_start < self.test_start < self.test_end:
            raise ValueError("Dataset split dates must be chronological and disjoint")
        for filename in (self.train_filename, self.validation_filename, self.test_filename):
            if Path(filename).name != filename or not filename.endswith(".csv"):
                raise ValueError("Dataset output names must be CSV filenames, not paths")
        if not self.sort_by:
            raise ValueError("sort_by must contain at least one stable column")

    @property
    def output_filenames(self) -> dict[str, str]:
        """Map existing builder split names to configured output filenames."""
        return {
            "TRAIN": self.train_filename,
            "VALIDATION": self.validation_filename,
            "TEST": self.test_filename,
        }

    def to_dict(self) -> dict:
        """Return the fully resolved, JSON-safe preparation settings."""
        return {
            "random_seed": self.random_seed,
            "splits": {
                "train_start": self.train_start.isoformat(),
                "validation_start": self.validation_start.isoformat(),
                "test_start": self.test_start.isoformat(),
                "test_end": self.test_end.isoformat(),
            },
            "output": {
                "train_filename": self.train_filename,
                "validation_filename": self.validation_filename,
                "test_filename": self.test_filename,
                "sort_by": list(self.sort_by),
            },
        }


def _date(value: object, name: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be an ISO date")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{name} must be an ISO date") from error


def _require_keys(values: object, expected: set[str], name: str) -> dict:
    if not isinstance(values, dict) or set(values) != expected:
        raise ValueError(f"{name} must contain exactly: {', '.join(sorted(expected))}")
    return values


def load_dataset_preparation_config(path: Path = DEFAULT_CONFIG) -> DatasetPreparationConfig:
    """Load a strict, Git-tracked dataset-preparation configuration."""
    try:
        values = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot load dataset-preparation config: {path}") from error
    values = _require_keys(values, EXPECTED_TOP_LEVEL_KEYS, "dataset-preparation config")
    splits = _require_keys(values["splits"], EXPECTED_SPLIT_KEYS, "splits")
    output = _require_keys(values["output"], EXPECTED_OUTPUT_KEYS, "output")
    if not isinstance(output["sort_by"], list) or not all(isinstance(name, str) for name in output["sort_by"]):
        raise ValueError("output.sort_by must be a list of column names")
    return DatasetPreparationConfig(
        random_seed=values["random_seed"],
        train_start=_date(splits["train_start"], "splits.train_start"),
        validation_start=_date(splits["validation_start"], "splits.validation_start"),
        test_start=_date(splits["test_start"], "splits.test_start"),
        test_end=_date(splits["test_end"], "splits.test_end"),
        train_filename=output["train_filename"],
        validation_filename=output["validation_filename"],
        test_filename=output["test_filename"],
        sort_by=tuple(output["sort_by"]),
    )
