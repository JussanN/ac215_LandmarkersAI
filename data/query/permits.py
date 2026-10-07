"""Exact-value permit lookups returning all source columns."""

import duckdb
import pandas as pd

from .connection import query_dataframe


def get_permits_by_borough(
    borough: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    return query_dataframe(
        "SELECT * FROM lpc_permit_applications WHERE borough = ?",
        [borough], connection=connection,
    )


def get_permits_by_block(
    block: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    return query_dataframe(
        "SELECT * FROM lpc_permit_applications WHERE block = ?",
        [block], connection=connection,
    )


def get_permits_by_borough_and_block(
    borough: str, block: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    return query_dataframe(
        "SELECT * FROM lpc_permit_applications WHERE borough = ? AND block = ?",
        [borough, block], connection=connection,
    )


def get_permits_by_address(
    address: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    return query_dataframe(
        "SELECT * FROM lpc_permit_applications WHERE address = ?",
        [address], connection=connection,
    )
