"""Source endpoints and paths, relative to the repository root."""

from pathlib import Path

PERMIT_DATASET_ID = "dpm2-m9mq"
BUILDING_DATASET_ID = "gpmc-yuvp"

SOCRATA_BASE_URL = "https://data.cityofnewyork.us/resource"
PERMIT_API_URL = f"{SOCRATA_BASE_URL}/{PERMIT_DATASET_ID}.json"
BUILDING_API_URL = f"{SOCRATA_BASE_URL}/{BUILDING_DATASET_ID}.json"

# Official Title 63 LPC Rules PDF. The RAG service uses the same document name.
LPC_RULES_URL = (
    "https://www.nyc.gov/assets/lpc/downloads/pdf/Rules/"
    "Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"
)
LPC_RULES_FILENAME = "Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"

PAGE_SIZE = 50000

# The review-pathway model starts its training cohort in 2019.  Keeping the
# source query aligned with that boundary avoids repeatedly downloading legacy
# permits that cannot enter the current model datasets.
PERMIT_START_DATE = "2019-01-01T00:00:00.000"
PERMIT_WHERE = f"received_date >= '{PERMIT_START_DATE}'"

RAW_DATA_DIR = Path("data/datasets/raw")
PERMIT_OUTPUT_PATH = RAW_DATA_DIR / "lpc_permits.csv"
BUILDING_OUTPUT_PATH = RAW_DATA_DIR / "lpc_buildings.csv"
