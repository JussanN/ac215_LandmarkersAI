"""Save all building source rows and columns without transformations."""

from pathlib import Path

import pandas as pd

from .config import BUILDING_API_URL, BUILDING_OUTPUT_PATH
from .socrata_client import fetch_dataset


def ingest_buildings(output_path: Path = BUILDING_OUTPUT_PATH) -> pd.DataFrame:
    df = pd.DataFrame(fetch_dataset(BUILDING_API_URL))
    if df.empty:
        raise ValueError("Building dataset is empty")
    required = {"block", "lot", "borough"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Building dataset missing required fields: {', '.join(sorted(missing))}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, engine="pyarrow", index=False)
    if not output_path.is_file():
        raise RuntimeError(f"Building Parquet output was not created: {output_path}")
    print(f"Buildings: rows={len(df)}, columns={len(df.columns)}, output={output_path}")
    return df
