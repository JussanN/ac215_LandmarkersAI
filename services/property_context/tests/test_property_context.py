"""Use the real query layer with small Parquet files and a mocked resolver."""

import json
from unittest.mock import Mock

import duckdb
import pandas as pd
import pytest
import requests

from data.query.connection import get_connection
from services.property_resolver import config, geoclient
from services.property_resolver.schemas import PropertyResolution

from .. import resolver
from ..schemas import PropertyContext

ADDRESS = "123 Example Street, Manhattan, NY"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("GEOCLIENT_API_KEY", raising=False)
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: None)

    def reject_network(*args, **kwargs):
        raise AssertionError("The context test suite must not call an external API.")

    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)


@pytest.fixture
def property_info(monkeypatch):
    info = PropertyResolution(
        input_address=ADDRESS, normalized_address="123 EXAMPLE STREET", borough="MANHATTAN",
        borough_code="1", block="123", lot="4", bbl="1001230004",
        latitude=40.75, longitude=-73.98, status="resolved",
    )
    monkeypatch.setattr(geoclient, "resolve_address", Mock(return_value=info))
    return info


@pytest.fixture
def raw_files(tmp_path):
    permits = tmp_path / "permits.parquet"
    buildings = tmp_path / "buildings.parquet"
    pd.DataFrame([{"docket": "fixture-only"}]).to_parquet(permits, index=False)
    rows = [
        {"bbl": "1001230004", "borough": "MN", "block": "123", "lot": "4",
         "lm_orig": "Original House", "lm_new": "House AKA", "hist_dist": "District A"},
        {"bbl": "1001230004", "borough": "MN", "block": "123", "lot": "4",
         "lm_orig": "Original House", "lm_new": "House AKA", "hist_dist": "District B"},
        {"bbl": "1001230004", "borough": "MN", "block": "123", "lot": "4",
         "lm_orig": "Original House", "lm_new": "House AKA", "hist_dist": "District A"},
        {"bbl": "1001230005", "borough": "MN", "block": "123", "lot": "5",
         "lm_orig": "0", "lm_new": "0", "hist_dist": "District A"},
        {"bbl": "1001230006", "borough": "MN", "block": "123", "lot": "6",
         "lm_orig": "Solo House", "lm_new": None, "hist_dist": "Individual Landmark"},
        {"bbl": "1001230007", "borough": "MN", "block": "123", "lot": "7",
         "lm_orig": "Scenic Park", "lm_new": "Scenic Park", "hist_dist": "Scenic Landmark"},
        {"bbl": "1001230008", "borough": "MN", "block": "123", "lot": "8",
         "lm_orig": "0", "lm_new": "0", "hist_dist": "Individual Landmark"},
        {"bbl": "1001230009", "borough": "MN", "block": "123", "lot": "9",
         "lm_orig": None, "lm_new": "0", "hist_dist": "  "},
        {"bbl": "3007400006", "borough": "bk", "block": "740", "lot": "6",
         "lm_orig": "0", "lm_new": "0", "hist_dist": "Brooklyn District"},
    ]
    for index, row in enumerate(rows):
        row.update(
            bin=str(1000000 + index), des_addres="123 Example Street",
            build_type="fixture building type", build_nme="An unrelated building name",
            the_geom={"type": "Point", "coordinates": [-73.98, 40.75]},
        )
    pd.DataFrame(rows).to_parquet(buildings, index=False)
    return permits, buildings


@pytest.fixture
def db(raw_files):
    conn = get_connection(*raw_files)
    try:
        yield conn
    finally:
        conn.close()


def test_bbl_match_preserves_all_rows_and_source_fields(db, property_info, monkeypatch):
    fallback = Mock(side_effect=AssertionError("Fallback must not run after a BBL match."))
    monkeypatch.setattr(resolver.buildings, "get_buildings_by_property", fallback)
    result = resolver.get_property_context(ADDRESS, connection=db)
    assert result.lookup_method == "BBL"
    assert result.status == "OK"
    assert result.lpc_match_found and result.is_lpc_designated
    assert result.is_individual_landmark and result.is_in_historic_district
    assert result.matching_record_count == len(result.matching_records) == 3
    assert result.landmark_names == ["House AKA", "Original House"]
    assert result.historic_district_names == ["District A", "District B"]
    assert {r["bin"] for r in result.matching_records} == {"1000000", "1000001", "1000002"}
    assert all(r["des_addres"] == "123 Example Street" for r in result.matching_records)
    assert result.matching_records[0]["the_geom"]["coordinates"] == [-73.98, 40.75]
    assert json.loads(result.model_dump_json())["matching_record_count"] == 3
    assert PropertyContext.model_validate(result.model_dump()) == result
    assert (result.borough, result.block, result.lot, result.bbl) == ("MANHATTAN", "123", "4", "1001230004")
    assert result.latitude == 40.75 and result.resolved_address == "123 EXAMPLE STREET"
    fallback.assert_not_called()
    assert db.execute("SELECT COUNT(*) FROM lpc_buildings").fetchone()[0] == 9


@pytest.mark.parametrize("bbl", [None, "1009990001"])
def test_bbl_missing_or_missed_falls_back_to_exact_property(db, property_info, bbl):
    property_info.bbl = bbl
    result = resolver.get_property_context(ADDRESS, connection=db)
    assert result.lookup_method == "BOROUGH_BLOCK_LOT"
    assert result.matching_record_count == 3
    assert result.bbl == bbl  # Resolver identity and source BBL remain separate.


@pytest.mark.parametrize("borough,code", [("BROOKLYN", "3"), ("BROOKLYN", None)])
def test_lowercase_lpc_borough_is_included_in_fallback(db, property_info, borough, code):
    property_info.bbl = None
    property_info.borough = borough
    property_info.borough_code = code
    property_info.block = "740"
    property_info.lot = "6"
    result = resolver.get_property_context(ADDRESS, connection=db)
    assert result.lookup_method == "BOROUGH_BLOCK_LOT"
    assert result.matching_record_count == 1
    assert result.matching_records[0]["borough"] == "bk"
    assert result.is_in_historic_district and not result.is_individual_landmark


def test_no_match_is_valid_not_a_system_error(db, property_info):
    property_info.bbl = "1001230999"
    property_info.lot = "999"
    result = resolver.get_property_context(ADDRESS, connection=db)
    assert result.status == "OK"
    assert result.lookup_method == "NO_MATCH"
    assert not result.lpc_match_found
    assert not result.is_lpc_designated
    assert not result.is_individual_landmark
    assert not result.is_in_historic_district
    assert result.landmark_names == result.historic_district_names == result.matching_records == []
    assert result.matching_record_count == 0
    assert result.bbl == "1001230999"


@pytest.mark.parametrize("lot,individual,district,designated,names", [
    ("5", False, True, True, []),
    ("6", True, False, True, ["Solo House"]),
    ("7", False, False, True, ["Scenic Park"]),
    ("8", True, False, True, []),
    ("9", False, False, False, []),
])
def test_actual_designation_labels_and_zero_sentinels(
    db, property_info, lot, individual, district, designated, names
):
    property_info.lot = lot
    property_info.bbl = f"100123{int(lot):04d}"
    result = resolver.get_property_context(ADDRESS, connection=db)
    assert result.lpc_match_found
    assert result.is_individual_landmark is individual
    assert result.is_in_historic_district is district
    assert result.is_lpc_designated is designated
    assert result.landmark_names == names
    assert not ({"Individual Landmark", "Scenic Landmark", "0"} & set(result.historic_district_names))


@pytest.mark.parametrize("code,status", [(400, "invalid_address"), (404, "not_found"), (502, "error"), (504, "error")])
def test_resolver_failure_never_opens_or_queries_duckdb(monkeypatch, property_info, code, status):
    resolve = Mock(side_effect=geoclient.ResolverError(code, "Safe resolver message.", status))
    monkeypatch.setattr(geoclient, "resolve_address", resolve)
    open_db = Mock(side_effect=AssertionError("No DuckDB after failed resolution."))
    lookup = Mock(side_effect=AssertionError("No query after failed resolution."))
    monkeypatch.setattr(resolver, "get_connection", open_db)
    monkeypatch.setattr(resolver.buildings, "get_buildings_by_bbl", lookup)
    monkeypatch.setattr(resolver.buildings, "get_buildings_by_property", lookup)
    result = resolver.get_property_context(ADDRESS)
    assert result.status == "ADDRESS_NOT_RESOLVED"
    assert result.message == "Safe resolver message."
    assert result.lookup_method == "NO_MATCH" and not result.lpc_match_found
    open_db.assert_not_called()
    lookup.assert_not_called()


def test_unresolved_response_does_not_query(monkeypatch, property_info):
    property_info.status = "not_found"
    property_info.message = "No match."
    open_db = Mock(side_effect=AssertionError("No DuckDB after unresolved response."))
    monkeypatch.setattr(resolver, "get_connection", open_db)
    result = resolver.get_property_context(ADDRESS)
    assert result.status == "ADDRESS_NOT_RESOLVED" and result.message == "No match."
    open_db.assert_not_called()


def test_missing_lot_does_not_classify_from_neighboring_properties(monkeypatch, property_info):
    property_info.bbl = None
    property_info.lot = None
    open_db = Mock(side_effect=AssertionError("Incomplete identifiers should not open DuckDB."))
    monkeypatch.setattr(resolver, "get_connection", open_db)
    result = resolver.get_property_context(ADDRESS)
    assert result.lookup_method == "NO_MATCH" and not result.is_lpc_designated
    assert "lacks complete property identifiers" in result.message
    open_db.assert_not_called()


def test_owned_connection_is_closed(raw_files, monkeypatch, property_info):
    opened = []

    def open_fixture():
        conn = get_connection(*raw_files)
        opened.append(conn)
        return conn

    monkeypatch.setattr(resolver, "get_connection", open_fixture)
    assert resolver.get_property_context(ADDRESS).matching_record_count == 3
    with pytest.raises(duckdb.Error):
        opened[0].execute("SELECT 1")


def test_missing_data_is_not_reported_as_no_match(monkeypatch, property_info):
    monkeypatch.setattr(resolver, "get_connection", Mock(side_effect=FileNotFoundError("Missing Parquet")))
    with pytest.raises(FileNotFoundError, match="Missing Parquet"):
        resolver.get_property_context(ADDRESS)


def test_missing_key_returns_unresolved_status(monkeypatch):
    open_db = Mock(side_effect=AssertionError("No DuckDB without successful resolution."))
    monkeypatch.setattr(resolver, "get_connection", open_db)
    result = resolver.get_property_context(ADDRESS)
    assert result.status == "ADDRESS_NOT_RESOLVED"
    assert "GEOCLIENT_API_KEY is not configured" in result.message
    open_db.assert_not_called()
