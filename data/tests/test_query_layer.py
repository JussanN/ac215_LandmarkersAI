import hashlib

import duckdb
import pandas as pd
import pytest

from data.query import buildings, connection, permits


@pytest.fixture
def raw_files(tmp_path):
    raw = tmp_path / "raw's data"
    raw.mkdir()
    permit_path = raw / "permits.parquet"
    building_path = raw / "buildings.parquet"
    pd.DataFrame([
        {"docket": "a", "borough": "Brooklyn", "block": "10", "lot": "1", "address": "O'Brien House"},
        {"docket": "b", "borough": "Brooklyn", "block": "20", "lot": "2", "address": "Two"},
        {"docket": "c", "borough": "Queens", "block": "10", "lot": "3", "address": "Three"},
    ]).to_parquet(permit_path, index=False)
    pd.DataFrame([
        {"bbl": "3010000001", "borough": "BK", "block": "10", "lot": "1", "hist_dist": "District A"},
        {"bbl": "3010000001", "borough": "BK", "block": "10", "lot": "1", "hist_dist": "District B"},
        {"bbl": "3010000002", "borough": "BK", "block": "10", "lot": "2", "hist_dist": "District A"},
        {"bbl": "4010000001", "borough": "QN", "block": "10", "lot": "1", "hist_dist": "District C"},
    ]).to_parquet(building_path, index=False)
    return permit_path, building_path


@pytest.fixture
def db(raw_files):
    conn = connection.get_connection(*raw_files)
    try:
        yield conn
    finally:
        conn.close()


def test_parquet_views_without_physical_tables(db, raw_files):
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in raw_files]
    assert db.execute("SELECT COUNT(*) FROM lpc_permit_applications").fetchone()[0] == 3
    assert db.execute("SELECT COUNT(*) FROM lpc_buildings").fetchone()[0] == 4
    assert db.execute("SELECT COUNT(*) FROM duckdb_tables() WHERE NOT internal").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM duckdb_views() WHERE NOT internal").fetchone()[0] == 2
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in raw_files] == before


def test_permit_lookups(db):
    result = permits.get_permits_by_borough("Brooklyn", connection=db)
    assert isinstance(result, pd.DataFrame)
    assert set(result["docket"]) == {"a", "b"}
    assert set(permits.get_permits_by_block("10", connection=db)["docket"]) == {"a", "c"}
    assert permits.get_permits_by_borough_and_block("Brooklyn", "10", connection=db)["docket"].tolist() == ["a"]
    assert permits.get_permits_by_address("O'Brien House", connection=db)["docket"].tolist() == ["a"]
    assert permits.get_permits_by_borough("BROOKLYN", connection=db).empty


def test_building_lookups_preserve_overlapping_designations(db):
    result = buildings.get_buildings_by_bbl("3010000001", connection=db)
    assert isinstance(result, pd.DataFrame)
    assert set(result["hist_dist"]) == {"District A", "District B"}
    assert len(buildings.get_buildings_by_borough_and_block("BK", "10", connection=db)) == 3
    assert len(buildings.get_buildings_by_property("BK", "10", connection=db)) == 3
    assert len(buildings.get_buildings_by_property("BK", "10", "1", connection=db)) == 2
    assert buildings.get_buildings_by_property("BK", "10", "01", connection=db).empty


@pytest.mark.parametrize("field", ["borough", "block", "address", "bbl", "lot"])
def test_query_values_cannot_change_sql(db, field):
    attack = "' OR 1=1; DROP VIEW lpc_buildings; --"
    queries = {
        "borough": lambda: permits.get_permits_by_borough(attack, connection=db),
        "block": lambda: permits.get_permits_by_block(attack, connection=db),
        "address": lambda: permits.get_permits_by_address(attack, connection=db),
        "bbl": lambda: buildings.get_buildings_by_bbl(attack, connection=db),
        "lot": lambda: buildings.get_buildings_by_property("BK", "10", attack, connection=db),
    }
    assert queries[field]().empty
    assert db.execute("SELECT COUNT(*) FROM lpc_buildings").fetchone()[0] == 4


@pytest.mark.parametrize("missing_index", [0, 1])
def test_missing_data_explains_recovery(raw_files, missing_index):
    raw_files[missing_index].unlink()
    with pytest.raises(FileNotFoundError, match="ingestion.run_ingestion or dvc checkout"):
        connection.get_connection(*raw_files)
    assert not raw_files[missing_index].exists()


@pytest.mark.parametrize("empty_index", [0, 1])
def test_empty_data_rejected(raw_files, empty_index):
    path = raw_files[empty_index]
    pd.read_parquet(path).iloc[:0].to_parquet(path, index=False)
    with pytest.raises(ValueError, match="dataset is empty"):
        connection.get_connection(*raw_files)


def test_unreadable_data_rejected(raw_files):
    raw_files[1].write_text("not a parquet file")
    with pytest.raises(duckdb.Error):
        connection.get_connection(*raw_files)


def test_lookup_without_caller_connection(raw_files, monkeypatch):
    opened = []
    real_get_connection = connection.get_connection

    def open_fixture():
        conn = real_get_connection(*raw_files)
        opened.append(conn)
        return conn

    monkeypatch.setattr(connection, "get_connection", open_fixture)
    assert len(buildings.get_buildings_by_bbl("3010000001")) == 2
    with pytest.raises(duckdb.Error):
        opened[0].execute("SELECT 1")
