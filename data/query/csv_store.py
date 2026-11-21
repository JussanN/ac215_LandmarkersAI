import io
import os
from google.cloud import storage
from pathlib import Path
import pandas as pd
from data.csv_io import read_csv
from .config import (BUILDINGS_CSV_PATH, PERMITS_CSV_PATH,
                     PREPARED_BUILDINGS_CSV_PATH)


def _load_csv_from_gcs(blob_path: str) -> pd.DataFrame:
    """Helper to stream any CSV from GCS directly into a pandas DataFrame."""
    bucket_name = os.environ.get("GCS_MODEL_BUCKET", "landmarkersai")
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    
    print(f"[Data] Streaming gs://{bucket_name}/{blob_path} directly into memory...")
    content = blob.download_as_bytes()
    frame = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False).astype(object)
    return frame.where(frame.notna(), None).replace("", None)


def load_permits(path: Path = PERMITS_CSV_PATH) -> pd.DataFrame:
    """Read the raw permit CSV into a DataFrame from GCS if configured, or locally."""
    bucket_name = os.environ.get("GCS_MODEL_BUCKET")
    if bucket_name:
        # Adjust this GCS prefix path if your raw permits live elsewhere in your bucket
        raw_prefix = os.environ.get("GCS_RAW_DATASET_PREFIX", "datasets/raw/")
        return _load_csv_from_gcs(f"{raw_prefix}lpc_permits.csv")
    return read_csv(path)


def load_buildings(path: Path = BUILDINGS_CSV_PATH) -> pd.DataFrame:
    """Read the raw building CSV into a DataFrame from GCS if configured, or locally."""
    bucket_name = os.environ.get("GCS_MODEL_BUCKET")
    if bucket_name:
        raw_prefix = os.environ.get("GCS_RAW_DATASET_PREFIX", "datasets/raw/")
        return _load_csv_from_gcs(f"{raw_prefix}lpc_buildings.csv")
    return read_csv(path)


def load_prepared_buildings() -> pd.DataFrame:
    """Read the prepared building CSV into a DataFrame from GCS if configured, or locally."""
    bucket_name = os.environ.get("GCS_MODEL_BUCKET")
    if bucket_name:
        prepared_prefix = os.environ.get("GCS_DATASET_PREFIX", "datasets/prepared/")
        return _load_csv_from_gcs(f"{prepared_prefix}lpc_buildings.csv")
    return read_csv(PREPARED_BUILDINGS_CSV_PATH)