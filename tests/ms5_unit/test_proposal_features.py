"""Check that the online feature builder selects the right GCS row."""

from unittest.mock import Mock

import pytest

from data.preparation.prepare_proposal import prepare_proposal
from data.query import csv_store
from services.property_resolver.schemas import PropertyResolution


CSV = (
    b"bbl_normalized,borough_normalized,block_normalized,lot_normalized,"
    b"is_individual_landmark,is_historic_district,is_scenic_landmark,designation_types,designation_names\n"
    b"1001000001,MANHATTAN,100,1,false,true,,HISTORIC_DISTRICT,Test District\n"
    b"1001000002,MANHATTAN,100,2,true,false,false,INDIVIDUAL,Other property\n"
)


@pytest.mark.parametrize("bbl,method", [("1001000001", "BBL"), (None, "BOROUGH_BLOCK_LOT")])
def test_prepared_cloud_csv_selects_one_exact_property(monkeypatch, bbl, method):
    client = Mock()
    client.bucket.return_value.blob.return_value.download_as_bytes.return_value = CSV
    monkeypatch.setattr(csv_store.storage, "Client", lambda: client)
    monkeypatch.setenv("GCS_MODEL_BUCKET", "unit-bucket")
    monkeypatch.setenv("GCS_DATASET_PREFIX", "release42/prepared/")
    resolved = PropertyResolution(
        input_address="Example address", normalized_address="Example Address", status="resolved",
        borough="MANHATTAN", block="100", lot="1", bbl=bbl,
    )

    result = prepare_proposal(resolved.input_address, "Replace existing wood windows", property_info=resolved)

    client.bucket.assert_called_once_with("unit-bucket")
    client.bucket.return_value.blob.assert_called_once_with("release42/prepared/lpc_buildings.csv")
    assert result["lookup"]["method"] == method
    assert result["lookup"]["matching_record_count"] == 1
    assert result["lookup"]["designation_names"] == ["Test District"]
    fields = result["model_inputs"]
    assert fields["feature_is_historic_district"] == "True"
    assert fields["feature_is_individual_landmark"] == "False"
    assert fields["feature_is_scenic_landmark"] == "UNKNOWN"
    assert fields["feature_borough_block"] == "MANHATTAN:100"
    assert fields["feature_work_tokens"]


def test_missing_prepared_release_propagates_storage_failure(monkeypatch):
    client = Mock()
    client.bucket.return_value.blob.return_value.download_as_bytes.side_effect = FileNotFoundError("test release")
    monkeypatch.setattr(csv_store.storage, "Client", lambda: client)
    monkeypatch.setenv("GCS_MODEL_BUCKET", "unit-bucket")

    with pytest.raises(FileNotFoundError, match="test release"):
        csv_store.load_prepared_buildings()
