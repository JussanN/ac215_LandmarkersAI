"""Run from the repository root: python -m data.ingestion.run_ingestion."""

from .ingest_buildings import ingest_buildings
from .ingest_permits import ingest_permits


def main() -> None:
    ingest_permits()
    ingest_buildings()


if __name__ == "__main__":
    main()
