"""Tests for deterministic dataset preparation and manifests."""

import json
from datetime import date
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


def test_monthly_manifest_trains_on_recent_labeled_permits(tmp_path: Path):
    prepared = tmp_path / "prepared_permits.csv"
    write_prepared_permits(prepared)
    frame = pd.read_csv(prepared)
    dates = [
        ("LP-2026-TRAIN", "2026-02-01"),
        ("LP-2026-VALID", "2026-05-01"),
        ("LP-2026-TEST", "2026-08-01"),
    ]
    for docket, received in dates:
        row = frame.iloc[0].copy()
        row["docket"] = docket
        row["received_date_parsed"] = received
        row["issue_date_parsed"] = received
        frame.loc[len(frame)] = row
    frame.to_csv(prepared, index=False)

    manifest_path = prepare_datasets(tmp_path / "rolling", prepared_permits=prepared, as_of_date=date(2026, 12, 11))
    manifest = json.loads(manifest_path.read_text())
    assert manifest["dataset_preparation"]["resolved_config"]["splits"] == {
        "train_start": "2019-01-01",
        "validation_start": "2026-04-01",
        "test_start": "2026-07-01",
        "test_end": "2026-10-01",
    }
    assert "LP-2026-TRAIN" in pd.read_csv(tmp_path / "rolling/train.csv")["audit_docket"].tolist()
    assert "LP-2026-VALID" in pd.read_csv(tmp_path / "rolling/validation.csv")["audit_docket"].tolist()
    assert "LP-2026-TEST" in pd.read_csv(tmp_path / "rolling/test.csv")["audit_docket"].tolist()
