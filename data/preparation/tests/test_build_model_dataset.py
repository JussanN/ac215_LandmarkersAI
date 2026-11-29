"""Tests for the reusable model-dataset builder."""

from pathlib import Path

import pandas as pd

from data.preparation.build_model_dataset import build_model_datasets
from data.preparation.modeling_policy import SplitDates


def test_builder_writes_each_temporal_split_to_given_paths(tmp_path: Path) -> None:
    prepared = tmp_path / "prepared_permits.csv"
    rows = []
    for docket, received, review_type in [
        ("LP-TRAIN", "2023-06-01", "STAFF"),
        ("LP-VALIDATION", "2024-06-01", "COMMISSION"),
        ("LP-TEST", "2025-06-01", "STAFF"),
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
    pd.DataFrame(rows).to_csv(prepared, index=False)
    outputs = {
        "TRAIN": tmp_path / "train.csv",
        "VALIDATION": tmp_path / "validation.csv",
        "TEST": tmp_path / "test.csv",
    }
    splits = SplitDates(
        train_start=pd.Timestamp("2023-01-01").date(),
        validation_start=pd.Timestamp("2024-01-01").date(),
        test_start=pd.Timestamp("2025-01-01").date(),
        test_end=pd.Timestamp("2026-01-01").date(),
    )

    summary = build_model_datasets(prepared, outputs, splits)

    assert summary.split_rows == {"TRAIN": 1, "VALIDATION": 1, "TEST": 1}
    assert summary.eligibility_counts["ELIGIBLE"] == 3
    assert pd.read_csv(outputs["TRAIN"])["audit_docket"].tolist() == ["LP-TRAIN"]
    assert pd.read_csv(outputs["VALIDATION"])["audit_docket"].tolist() == ["LP-VALIDATION"]
    assert pd.read_csv(outputs["TEST"])["audit_docket"].tolist() == ["LP-TEST"]
