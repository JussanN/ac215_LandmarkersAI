"""Save all building source rows and columns without transformations."""

from pathlib import Path

import pandas as pd

from data.csv_io import write_csv_snapshot

from .config import BUILDING_API_URL, BUILDING_DATASET_ID, BUILDING_OUTPUT_PATH
from .socrata_client import fetch_dataset


def ingest_buildings(output_path: Path = BUILDING_OUTPUT_PATH) -> pd.DataFrame:
    records = fetch_dataset(BUILDING_API_URL)
    df = pd.DataFrame(records, dtype=object)
    if df.empty:
        raise ValueError("Building dataset is empty")
    required = {"block", "lot", "borough"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Building dataset missing required fields: {', '.join(sorted(missing))}")

    write_csv_snapshot(records, output_path, source={"dataset_id": BUILDING_DATASET_ID, "url": BUILDING_API_URL})
    print(f"Buildings: rows={len(df)}, columns={len(df.columns)}, output={output_path}")
    return df
