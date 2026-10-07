"""Load only the requested CSV dataset; callers may reuse the DataFrame."""

from pathlib import Path

import pandas as pd

from data.csv_io import read_csv

from .config import (BUILDINGS_CSV_PATH, PERMITS_CSV_PATH,
                     PREPARED_BUILDINGS_CSV_PATH, PREPARED_PERMITS_CSV_PATH)


def load_permits(path: Path = PERMITS_CSV_PATH) -> pd.DataFrame:
    return read_csv(path)


def load_buildings(path: Path = BUILDINGS_CSV_PATH) -> pd.DataFrame:
    return read_csv(path)


def load_prepared_permits() -> pd.DataFrame:
    return read_csv(PREPARED_PERMITS_CSV_PATH)


def load_prepared_buildings() -> pd.DataFrame:
    return read_csv(PREPARED_BUILDINGS_CSV_PATH)
