"""Save every permit source row and column without date filtering."""

from pathlib import Path
import pandas as pd
from data.csv_io import write_csv
from .config import PERMIT_API_URL, PERMIT_OUTPUT_PATH, PERMIT_WHERE
from .socrata_client import fetch_dataset


def ingest_permits(output_path: Path = PERMIT_OUTPUT_PATH) -> pd.DataFrame:
    """Download and save every LPC permit row as a raw CSV."""
    records = fetch_dataset(PERMIT_API_URL, where=PERMIT_WHERE)
    df = pd.DataFrame(records, dtype=object)
    if df.empty:
        raise ValueError("Permit dataset is empty")
    required = {"received_date", "address", "block", "lot", "borough"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Permit dataset missing required fields: {', '.join(sorted(missing))}")

    write_csv(df, output_path)
    print(
        f"Permits (received on or after 2019-01-01): rows={len(df)}, "
        f"columns={len(df.columns)}, output={output_path}"
    )
    return df
