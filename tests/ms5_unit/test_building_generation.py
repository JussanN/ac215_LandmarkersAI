from unittest.mock import Mock

import pytest

from data.query import csv_store


def test_release_loads_named_generation_once_and_isolates_callers(monkeypatch):
    client = Mock()
    bucket = client.bucket.return_value
    bucket.blob.return_value.download_as_bytes.return_value = b"bbl\n000123\n"
    monkeypatch.setattr(csv_store.storage, "Client", lambda: client)
    monkeypatch.setenv("GCS_MODEL_BUCKET", "test-pinned-release")
    monkeypatch.setenv("GCS_DATASET_PREFIX", "prepared/")
    monkeypatch.setenv("PREPARED_BUILDINGS_GENERATION", "21004")
    csv_store._pinned_buildings.cache_clear()

    first = csv_store.load_prepared_buildings()
    first.loc[0, "bbl"] = "local edit"
    assert csv_store.load_prepared_buildings().loc[0, "bbl"] == "000123"
    bucket.blob.assert_called_once_with("prepared/lpc_buildings.csv", generation=21004)

    monkeypatch.setenv("PREPARED_BUILDINGS_GENERATION", "21005")
    csv_store.load_prepared_buildings()
    bucket.blob.assert_called_with("prepared/lpc_buildings.csv", generation=21005)
    assert bucket.blob.call_count == 2


@pytest.mark.parametrize("value", ["", "0", "-7", "not-a-generation"])
def test_invalid_generation_never_reads_latest(monkeypatch, value):
    monkeypatch.setenv("GCS_MODEL_BUCKET", "test-bucket")
    monkeypatch.setenv("PREPARED_BUILDINGS_GENERATION", value)
    with pytest.raises(ValueError, match="positive GCS"):
        csv_store.load_prepared_buildings()
