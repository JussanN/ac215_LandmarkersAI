"""Protect the expensive Vertex pipeline from unchanged or unknown source data."""

import io
import json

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


def test_unchanged_data_skips_vertex_and_changed_data_enables_it():
    original = {"permits": 100, "buildings": 200}
    marker = Marker()

    changed, reason = ml_data_change.probe(marker, original)
    assert changed is False
    assert "baseline" in reason
    assert marker.data["sources"] == original
    assert marker.uploads[0]["if_generation_match"] == 0

    changed, reason = ml_data_change.probe(marker, original)
    assert changed is False
    assert "unchanged" in reason
    assert len(marker.uploads) == 1

    changed, reason = ml_data_change.probe(marker, {"permits": 101, "buildings": 200})
    assert changed is True
    assert "changed" in reason
    assert len(marker.uploads) == 1

    ml_data_change.write_marker(marker, {"permits": 101, "buildings": 200}, "run-123")
    assert marker.data["run_id"] == "run-123"
    assert ml_data_change.probe(marker, {"permits": 101, "buildings": 200})[0] is False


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
        ml_data_change.probe(marker, {"permits": 100, "buildings": 200})
