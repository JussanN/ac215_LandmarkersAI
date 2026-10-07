"""CSV snapshots with reversible null/JSON encoding and source metadata."""

import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

NULL_MARKER = r"\N"
ESCAPE_PREFIX = "\\"


def metadata_path(path: Path) -> Path:
    return Path(f"{path}.metadata.json")


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _encode(value: object, encoding: str) -> str:
    if value is None:
        return NULL_MARKER
    text = json.dumps(value, ensure_ascii=False, allow_nan=False) if encoding == "json" else value
    return ESCAPE_PREFIX + text if text.startswith(ESCAPE_PREFIX) else text


def _decode(text: str, encoding: str) -> object:
    if text == NULL_MARKER:
        return None
    if text.startswith(ESCAPE_PREFIX):
        text = text[1:]
    return json.loads(text) if encoding == "json" else text


def write_csv_snapshot(
    records: list[dict], path: Path, *, source: dict | None = None,
) -> dict:
    """Stage the complete data and metadata before replacing an existing snapshot.

    Text-only columns stay text. Other columns use JSON so mixed types and
    nested geometry round-trip without guessing types from their appearance.
    """
    path = Path(path)
    if not records:
        raise ValueError("Cannot write an empty source snapshot")
    columns = list(dict.fromkeys(key for record in records for key in record))
    if not columns:
        raise ValueError("Source snapshot has no columns")
    source_types = {column: set() for column in columns}
    for record in records:
        for column, value in record.items():
            source_types[column].add(type(value).__name__)
    fields = {
        column: {
            "encoding": "string" if types <= {"str", "NoneType"} else "json",
            "source_types": sorted(types),
        }
        for column, types in source_types.items()
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_paths = []
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as file:
            csv_temp = Path(file.name)
            temporary_paths.append(csv_temp)
            writer = csv.writer(file)
            writer.writerow(columns)
            for record in records:
                writer.writerow([
                    _encode(record.get(column), fields[column]["encoding"])
                    for column in columns
                ])
        sha256 = file_hash(csv_temp)
        metadata = {
            "format_version": 1,
            "snapshot_id": f"sha256:{sha256}",
            "sha256": sha256,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "source": source or {},
            "row_count": len(records),
            "columns": columns,
            "fields": fields,
            "filters_applied": [],
            "csv": {"encoding": "utf-8", "null_marker": NULL_MARKER, "escape_prefix": ESCAPE_PREFIX},
        }
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.metadata.", suffix=".tmp", delete=False,
        ) as file:
            json_temp = Path(file.name)
            temporary_paths.append(json_temp)
            json.dump(metadata, file, ensure_ascii=False, indent=2)
            file.write("\n")
        os.replace(csv_temp, path)
        os.replace(json_temp, metadata_path(path))
        return metadata
    finally:
        for temporary_path in temporary_paths:
            temporary_path.unlink(missing_ok=True)


def read_csv_snapshot(path: Path) -> pd.DataFrame:
    """Read only a complete snapshot matching its recorded schema and hash."""
    path = Path(path)
    for required_path in (path, metadata_path(path)):
        if not required_path.is_file():
            raise FileNotFoundError(
                f"Missing CSV snapshot file: {required_path}. From the repository root, "
                "run python -m data.ingestion.run_ingestion or restore the CSV with "
                "dvc checkout and its matching metadata from Git."
            )
    metadata = json.loads(metadata_path(path).read_text(encoding="utf-8"))
    if metadata.get("format_version") != 1:
        raise ValueError(f"Unsupported CSV snapshot format: {path}")
    if file_hash(path) != metadata["sha256"]:
        raise ValueError(f"CSV does not match its snapshot metadata: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")
    if list(frame.columns) != metadata["columns"] or len(frame) != metadata["row_count"]:
        raise ValueError(f"CSV rows/columns do not match snapshot metadata: {path}")
    if frame.empty:
        raise ValueError(f"Raw CSV dataset is empty: {path}")
    for column in frame.columns:
        frame[column] = pd.Series(
            [_decode(value, metadata["fields"][column]["encoding"]) for value in frame[column]],
            index=frame.index, dtype=object,
        )
    frame.attrs["snapshot_id"] = metadata["snapshot_id"]
    return frame
