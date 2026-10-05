"""Preserve permit source columns and apply only the received-date cutoff."""

from pathlib import Path

import pandas as pd

from .config import PERMIT_API_URL, PERMIT_CUTOFF_DATE, PERMIT_OUTPUT_PATH
from .socrata_client import fetch_dataset


def ingest_permits(output_path: Path = PERMIT_OUTPUT_PATH) -> pd.DataFrame:
    df = pd.DataFrame(fetch_dataset(PERMIT_API_URL))
    if df.empty:
        raise ValueError("Permit dataset is empty")
    required = {"received_date", "address", "block", "lot", "borough"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Permit dataset missing required fields: {', '.join(sorted(missing))}")

    source_count = len(df)
    df["received_date"] = pd.to_datetime(df["received_date"], errors="coerce")
    missing_dates = int(df["received_date"].isna().sum())
    df = df[df["received_date"] < PERMIT_CUTOFF_DATE].copy()
    if df.empty:
        raise ValueError("Permit dataset is empty after the received_date cutoff")
    if df["received_date"].isna().any() or (df["received_date"] >= PERMIT_CUTOFF_DATE).any():
        raise ValueError("Retained permits must have received_date before 2024-08-01")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, engine="pyarrow", index=False)
    if not output_path.is_file():
        raise RuntimeError(f"Permit Parquet output was not created: {output_path}")
    print(f"Permits: source rows={source_count}, filtered rows={len(df)}, "
          f"missing/unparseable received_date={missing_dates}, output={output_path}")
    return df
