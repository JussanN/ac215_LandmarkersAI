"""Load only the requested CSV dataset; callers may reuse the DataFrame."""

from pathlib import Path
import pandas as pd
from data.csv_io import read_csv
from .config import (BUILDINGS_CSV_PATH, PERMITS_CSV_PATH,
                     PREPARED_BUILDINGS_CSV_PATH)


def load_permits(path: Path = PERMITS_CSV_PATH) -> pd.DataFrame:
    """Read the raw permit CSV into a DataFrame."""
    return read_csv(path)


def load_buildings(path: Path = BUILDINGS_CSV_PATH) -> pd.DataFrame:
    """Read the raw building CSV into a DataFrame."""
    return read_csv(path)


def load_prepared_buildings() -> pd.DataFrame:
    """Read the prepared building CSV into a DataFrame."""
    return read_csv(PREPARED_BUILDINGS_CSV_PATH)
