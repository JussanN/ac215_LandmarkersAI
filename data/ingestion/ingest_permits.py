"""Save every permit source row and column without date filtering."""

from pathlib import Path

import pandas as pd

from data.csv_io import write_csv_snapshot

from .config import PERMIT_API_URL, PERMIT_DATASET_ID, PERMIT_OUTPUT_PATH
from .socrata_client import fetch_dataset


def ingest_permits(output_path: Path = PERMIT_OUTPUT_PATH) -> pd.DataFrame:
    records = fetch_dataset(PERMIT_API_URL)
    df = pd.DataFrame(records, dtype=object)
    if df.empty:
        raise ValueError("Permit dataset is empty")
    required = {"received_date", "address", "block", "lot", "borough"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Permit dataset missing required fields: {', '.join(sorted(missing))}")

    write_csv_snapshot(records, output_path, source={"dataset_id": PERMIT_DATASET_ID, "url": PERMIT_API_URL})
    print(f"Permits: rows={len(df)}, columns={len(df.columns)}, output={output_path}")
    return df
