"""Source endpoints and paths, relative to the repository root."""

from pathlib import Path

PERMIT_DATASET_ID = "dpm2-m9mq"
BUILDING_DATASET_ID = "gpmc-yuvp"

SOCRATA_BASE_URL = "https://data.cityofnewyork.us/resource"
PERMIT_API_URL = f"{SOCRATA_BASE_URL}/{PERMIT_DATASET_ID}.json"
BUILDING_API_URL = f"{SOCRATA_BASE_URL}/{BUILDING_DATASET_ID}.json"

PAGE_SIZE = 50000
PERMIT_CUTOFF_DATE = "2024-08-01"

RAW_DATA_DIR = Path("data/datasets/raw")
PERMIT_OUTPUT_PATH = RAW_DATA_DIR / "lpc_permits.parquet"
BUILDING_OUTPUT_PATH = RAW_DATA_DIR / "lpc_buildings.parquet"
