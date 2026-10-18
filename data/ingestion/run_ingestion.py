"""Download one bounded raw snapshot."""

from .config import BUILDING_API_URL, BUILDING_OUTPUT_PATH, PERMIT_API_URL, PERMIT_OUTPUT_PATH, PERMIT_WHERE
from .ingest_buildings import ingest_buildings
from .ingest_permits import ingest_permits


def main() -> None:
    """Download both sources before replacing either existing snapshot."""
    permit_staging = PERMIT_OUTPUT_PATH.with_name(".lpc_permits.staging.csv")
    building_staging = BUILDING_OUTPUT_PATH.with_name(".lpc_buildings.staging.csv")
    try:
        ingest_permits(permit_staging)
        ingest_buildings(building_staging)
        permit_staging.replace(PERMIT_OUTPUT_PATH)
        building_staging.replace(BUILDING_OUTPUT_PATH)
    finally:
        permit_staging.unlink(missing_ok=True)
        building_staging.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
