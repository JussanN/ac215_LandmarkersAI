"""Exact-value property/designation lookups, preserving overlapping records."""

import duckdb
import pandas as pd

from .connection import query_dataframe


def get_buildings_by_borough_and_block(
    borough: str, block: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    return query_dataframe(
        "SELECT * FROM lpc_buildings WHERE borough = ? AND block = ?",
        [borough, block], connection=connection,
    )


def get_buildings_by_bbl(
    bbl: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    return query_dataframe(
        "SELECT * FROM lpc_buildings WHERE bbl = ?",
        [bbl], connection=connection,
    )


def get_buildings_by_property(
    borough: str, block: str, lot: str | None = None,
    *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    if lot is None:
        return get_buildings_by_borough_and_block(borough, block, connection=connection)
    return query_dataframe(
        "SELECT * FROM lpc_buildings WHERE borough = ? AND block = ? AND lot = ?",
        [borough, block, lot], connection=connection,
    )
