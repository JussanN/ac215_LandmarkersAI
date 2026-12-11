"""Tests for deterministic dataset preparation and manifests."""

import json
from pathlib import Path

import pandas as pd

from modeling.prepare_datasets import git_commit, prepare_datasets


def write_prepared_permits(path: Path) -> None:
    rows = []
    for docket, received, review_type in [
        ("LP-TEST", "2025-06-01", "STAFF"),
        ("LP-TRAIN", "2023-06-01", "STAFF"),
        ("LP-VALIDATION", "2024-06-01", "COMMISSION"),
    ]:
        rows.append(
            {
                "docket": docket,
                "received_date_parsed": received,
                "issue_date_parsed": received,
                "review_type": review_type,
                "regulation_type": "Certificate of No Effect",
                "assigned_labels": "WINDOWS_DOORS",
                "borough_status": "VALID",
                "block_status": "VALID",
                "review_type_mapping_status": "APPROVED",
                "worktypes": "WINDOW REPLACEMENT",
                "borough_normalized": "MANHATTAN",
                "borough_block": "MANHATTAN:1",
                "is_individual_landmark": "",
                "is_historic_district": "",
                "is_scenic_landmark": "",
                "lmnametype": "",
                "lot": "1",
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)


def test_preparation_writes_deterministic_csvs_and_manifest(tmp_path: Path):
    prepared = tmp_path / "prepared_permits.csv"
    write_prepared_permits(prepared)
    Path(f"{prepared}.dvc").write_text("outs:\n- md5: source-hash\n")

    first_manifest = prepare_datasets(tmp_path / "first", prepared_permits=prepared)
    second_manifest = prepare_datasets(tmp_path / "second", prepared_permits=prepared)  # noqa: F841

    for name in ("train.csv", "validation.csv", "test.csv", "dataset_manifest.json"):
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    manifest = json.loads(first_manifest.read_text())
    assert manifest["source"]["prepared_permits"]["dvc_hash"] == "source-hash"
    assert manifest["outputs"]["train"]["rows"] == 1
    assert manifest["outputs"]["train"]["columns"][0] == "review_type"


def test_git_commit_falls_back_when_git_is_unavailable(monkeypatch):
    def missing_git(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("modeling.prepare_datasets.subprocess.run", missing_git)

    monkeypatch.setenv("GIT_COMMIT", "a" * 40)
    assert git_commit() == "a" * 40

    monkeypatch.delenv("GIT_COMMIT")
    assert git_commit() == "UNKNOWN"
