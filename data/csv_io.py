"""Ordinary CSV files: blank cells are missing; nested values use JSON."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd


def write_csv(data, path: Path) -> int:
    """Write a DataFrame or chunks of DataFrames, replacing the file only on success."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    chunks = [data] if isinstance(data, pd.DataFrame) else data
    total, columns = 0, None
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                            dir=path.parent, suffix=".tmp", delete=False) as output:
        temporary = Path(output.name)
        try:
            for frame in chunks:
                if frame.empty:
                    continue
                if columns is None:
                    columns = list(frame.columns)
                elif list(frame.columns) != columns:
                    raise ValueError("CSV chunks must have the same columns")
                frame = frame.copy()
                for column in frame.select_dtypes(include="object"):
                    frame[column] = frame[column].map(
                        lambda value: json.dumps(value, ensure_ascii=False)
                        if isinstance(value, (dict, list)) else value
                    )
                frame.to_csv(output, index=False, header=total == 0, lineterminator="\n")
                total += len(frame)
            if not total:
                raise ValueError("Cannot write an empty dataset")
            output.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return total


def read_csv(path: Path) -> pd.DataFrame:
    """Keep identifiers as text and decode building geometry for existing consumers."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False).astype(object)
    frame = frame.where(frame.notna(), None).replace("", None)
    if "the_geom" in frame:
        frame["the_geom"] = frame["the_geom"].map(
            lambda value: json.loads(value) if value is not None else None
        )
    return frame
