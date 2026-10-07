"""In-memory DuckDB views over local Parquet; no physical dataset tables."""

from pathlib import Path
from typing import Sequence

import duckdb
import pandas as pd

from .config import BUILDINGS_PARQUET_PATH, PERMITS_PARQUET_PATH


def get_connection(
    permits_path: Path = PERMITS_PARQUET_PATH,
    buildings_path: Path = BUILDINGS_PARQUET_PATH,
) -> duckdb.DuckDBPyConnection:
    """Open and validate both views. The caller owns and closes the connection."""
    sources = {
        "lpc_permit_applications": Path(permits_path),
        "lpc_buildings": Path(buildings_path),
    }
    missing = [str(path) for path in sources.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"Missing raw Parquet file(s): {', '.join(missing)}. From the repository "
            "root, run python -m data.ingestion.run_ingestion or dvc checkout first."
        )

    connection = duckdb.connect(":memory:")
    try:
        for name, path in sources.items():
            # The relational API safely handles paths, including embedded quotes.
            connection.read_parquet(str(path)).create_view(name)
            if connection.table(name).limit(1).fetchone() is None:
                raise ValueError(f"Raw Parquet dataset is empty: {path}")
    except Exception:
        connection.close()
        raise
    return connection


def query_dataframe(
    sql: str,
    parameters: Sequence[object],
    *,
    connection: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Execute a parameterized query; close connections created by this helper."""
    if connection is not None:
        return connection.execute(sql, parameters).fetchdf()
    owned = get_connection()
    try:
        return owned.execute(sql, parameters).fetchdf()
    finally:
        owned.close()
