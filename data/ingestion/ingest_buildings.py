"""Save all building source rows and columns without transformations."""

from pathlib import Path
import pandas as pd
from data.csv_io import write_csv
from .config import BUILDING_API_URL, BUILDING_OUTPUT_PATH
from .socrata_client import fetch_dataset


def ingest_buildings(output_path: Path = BUILDING_OUTPUT_PATH) -> pd.DataFrame:
    """Download and save every LPC building row as a raw CSV."""
    records = fetch_dataset(BUILDING_API_URL)
    df = pd.DataFrame(records, dtype=object)
    if df.empty:
        raise ValueError("Building dataset is empty")
    required = {"block", "lot", "borough"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Building dataset missing required fields: {', '.join(sorted(missing))}")

    write_csv(df, output_path)
    print(f"Buildings: rows={len(df)}, columns={len(df.columns)}, output={output_path}")
    return df
