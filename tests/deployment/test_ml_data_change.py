"""Protect the expensive Vertex pipeline from unchanged or unknown source data."""

import io
import json
from datetime import date

import pytest
from google.api_core.exceptions import NotFound

from scripts import ml_data_change


class Marker:
    def __init__(self, data=None):
        self.data = data
        self.uploads = []

    def download_as_bytes(self):
        if self.data is None:
            raise NotFound("marker absent")
        return json.dumps(self.data).encode()

    def upload_from_string(self, value, **options):
        self.data = json.loads(value)
        self.uploads.append(options)


def eligible_record(docket, received, review_type="STAFF"):
    return {
        "docket": docket,
        "received_date_parsed": received,
        "issue_date_parsed": received,
        "review_type": review_type,
        "regulation_type": "Certificate of No Effect",
        "assigned_labels": "WINDOWS_DOORS",
        "borough_status": "VALID",
        "block_status": "VALID",
    }


def test_monthly_gate_counts_only_new_trainable_labeled_permits(monkeypatch):
    monkeypatch.setattr(ml_data_change, "prepared_permit", lambda record: record)
    original = {"permits": 100, "buildings": 200}
    marker = Marker()
    as_of = date(2026, 12, 11)  # train < April, validate April-June, test July-September
    records = [
        eligible_record(f"LP-{number}", "2025-06-01", "COMMISSION" if number < 10 else "STAFF")
        for number in range(500)
    ]
    records.append(eligible_record("LP-FUTURE", "2026-08-01", "COMMISSION"))

    ready, reason, permits, commission = ml_data_change.probe(marker, original, records, as_of)
    assert ready is True
    assert (permits, commission) == (500, 10)
    assert "retraining enabled" in reason
    assert marker.data is None

    ready, _, permits, commission = ml_data_change.probe(marker, original, records[:-2], as_of)
    assert ready is False
    assert (permits, commission) == (499, 10)

    records[9]["review_type"] = "STAFF"
    ready, _, permits, commission = ml_data_change.probe(marker, original, records, as_of)
    assert ready is False
    assert (permits, commission) == (500, 9)

    ml_data_change.write_marker(marker, original, "run-123", date(2026, 4, 1))
    assert marker.data["run_id"] == "run-123"
    assert marker.data["train_end"] == "2026-04-01"
    assert ml_data_change.probe(marker, original, records, as_of)[0] is False


def test_2026_training_data_becomes_eligible_in_later_window(monkeypatch):
    monkeypatch.setattr(ml_data_change, "prepared_permit", lambda record: record)
    records = [eligible_record("LP-2026", "2026-02-01")]
    assert ml_data_change.count_new_eligible(records, date(2024, 1, 1), date(2026, 12, 11)) == (1, 0)


def test_missing_or_mismatched_socrata_metadata_fails_closed():
    def open_url(request, timeout):
        assert timeout == 30
        dataset_id = request.full_url.rsplit("/", 1)[-1].removesuffix(".json")
        value = 100 if dataset_id == "dpm2-m9mq" else 200
        return io.BytesIO(json.dumps({"id": dataset_id, "rowsUpdatedAt": value}).encode())

    assert ml_data_change.fetch_source_versions(open_url) == {"permits": 100, "buildings": 200}

    def stale_metadata(request, timeout):
        return io.BytesIO(json.dumps({"id": "wrong", "rowsUpdatedAt": 100}).encode())

    with pytest.raises(ValueError, match="Unexpected metadata ID"):
        ml_data_change.fetch_source_versions(stale_metadata)

    with pytest.raises(ValueError, match="Invalid permits"):
        ml_data_change.validate_versions({"permits": None, "buildings": 200})


def test_corrupt_marker_stops_before_training():
    marker = Marker({"sources": {"permits": 100}})
    with pytest.raises(ValueError, match="Expected permit and building"):
        ml_data_change.probe(marker, {"permits": 100, "buildings": 200}, [], date(2026, 12, 11))
