"""Check preparation entry points and invalid records with small local inputs."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from data.preparation import modeling_policy, prepare_buildings, prepare_permits, prepare_proposal, transforms


def test_permit_preparation_preserves_source_and_audits_unknown_work():
    record = {
        "docket": "LP-1",
        "borough": "MANHATTAN",
        "block": "12",
        "lot": "3",
        "worktypes": "WINDOW REPLACEMENT; UNRECOGNIZED GLASS SPELL",
        "regulation_type": "Certificate of No Effect",
        "received_date": "2023-05-01",
        "issue_date": "2023-06-01",
        "expiration_date": "2024-06-01",
        "lmnametype": "Historic District",
    }
    prepared = transforms.prepared_permit(record)
    assert prepared["worktypes"] == record["worktypes"]
    assert prepared["docket"] == "LP-1"
    assert prepared["worktypes_normalized"]
    assert prepared["received_date_parsed"] == "2023-05-01"
    assert prepared["review_type"] == "STAFF"
    assert prepared["unlabeled_text"] or prepared["worktype_ambiguous"]
    with pytest.raises(ValueError, match="overwrite"):
        transforms.add_derived(record, {"docket": "changed"})


def test_preparation_commands_write_all_rows_and_detect_loss(monkeypatch, tmp_path: Path):
    permits = pd.DataFrame(
        [
            {
                "docket": "LP-1",
                "borough": "MANHATTAN",
                "block": "1",
                "lot": "2",
                "worktypes": "WINDOW REPLACEMENT",
                "regulation_type": "Certificate of No Effect",
                "received_date": "2023-01-01",
                "issue_date": "2023-02-01",
                "lmnametype": "",
            }
        ]
    )
    buildings = pd.DataFrame(
        [
            {
                "bbl": "1000010002",
                "borough": "MANHATTAN",
                "block": "1",
                "lot": "2",
                "lmnametype": "Historic District",
            }
        ]
    )
    monkeypatch.setattr(prepare_permits, "load_permits", lambda: permits)
    monkeypatch.setattr(prepare_buildings, "load_buildings", lambda: buildings)
    monkeypatch.setattr(prepare_permits, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(prepare_buildings, "REPO_ROOT", tmp_path)
    prepare_permits.main()
    prepare_buildings.main()
    assert len(pd.read_csv(tmp_path / "data/datasets/prepared/lpc_permits.csv")) == 1
    assert len(pd.read_csv(tmp_path / "data/datasets/prepared/lpc_buildings.csv")) == 1
    monkeypatch.setattr(prepare_permits, "write_csv", lambda chunks, output: 0)
    with pytest.raises(ValueError, match="lost permit rows"):
        prepare_permits.main()


def test_proposal_uses_the_same_work_tokens_and_handles_unknown_property(monkeypatch):
    property_info = SimpleNamespace(
        input_address="17 King St",
        normalized_address="17 KING STREET",
        borough="MANHATTAN",
        block="12",
        lot="3",
        bbl="1000120003",
        latitude=None,
        longitude=None,
    )
    buildings = pd.DataFrame(
        [
            {
                "bbl": "1000120003",
                "bbl_normalized": "1000120003",
                "borough_normalized": "MANHATTAN",
                "block_normalized": "12",
                "lot_normalized": "3",
                "is_individual_landmark": "False",
                "is_historic_district": "True",
                "is_scenic_landmark": "False",
                "designation_types": "HISTORIC_DISTRICT",
                "designation_names": "Sample District",
            }
        ]
    )
    monkeypatch.setattr(prepare_proposal, "load_prepared_buildings", lambda: buildings)
    result = prepare_proposal.prepare_proposal("17 King St", "WINDOW REPLACEMENT", property_info=property_info)
    assert "work_windows_doors" in result["model_inputs"]["feature_work_tokens"]
    assert result["model_inputs"]["feature_is_historic_district"] == "True"
    assert result["lookup"]["lpc_match_found"] is True
    property_info.bbl = None
    property_info.borough = None
    result = prepare_proposal.prepare_proposal("17 King St", "WINDOW REPLACEMENT", property_info=property_info)
    assert result["model_inputs"]["feature_borough"] == "UNKNOWN"
    assert result["lookup"]["lpc_match_found"] is False


def test_eligibility_rejects_unusable_labels_and_late_decisions():
    splits = modeling_policy.SplitDates(date(2023, 1, 1), date(2024, 1, 1), date(2025, 1, 1), date(2026, 1, 1))
    decision = next(iter(modeling_policy.PERMIT_DECISIONS))
    row = {
        "received_date_parsed": "2023-06-01",
        "issue_date_parsed": "2023-07-01",
        "docket": "LP-1",
        "review_type": "STAFF",
        "regulation_type": decision,
        "assigned_labels": "WINDOWS_DOORS",
        "borough_status": "VALID",
        "block_status": "VALID",
    }
    assert modeling_policy.eligibility(row, set(), splits) == ("TRAIN", "")
    for change, reason in [
        ({"issue_date_parsed": "2024-01-01"}, "DECISION_AFTER_SPLIT_CUTOFF"),
        ({"review_type": "UNKNOWN"}, "NO_APPROVED_REVIEW_LABEL"),
        ({"assigned_labels": ""}, "NO_PHYSICAL_WORK_LABEL"),
        ({"block_status": "INVALID"}, "INVALID_BOROUGH_OR_BLOCK"),
    ]:
        assert modeling_policy.eligibility({**row, **change}, set(), splits)[1] == reason
