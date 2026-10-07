"""Load only the requested CSV dataset; callers may reuse the DataFrame."""

from pathlib import Path

import pandas as pd

from data.csv_io import read_csv_snapshot

from .config import BUILDINGS_CSV_PATH, PERMITS_CSV_PATH


def load_permits(path: Path = PERMITS_CSV_PATH) -> pd.DataFrame:
    return read_csv_snapshot(path)


def load_buildings(path: Path = BUILDINGS_CSV_PATH) -> pd.DataFrame:
    return read_csv_snapshot(path)
