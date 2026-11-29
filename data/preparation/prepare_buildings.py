"""Write every building row with property-level designation and identifier columns."""

import pandas as pd

from data.csv_io import write_csv
from data.normalization.designations import normalize_building_designations
from data.query.csv_store import load_buildings

from .config import REPO_ROOT
from .transforms import add_derived, designation_columns, identifier_columns


def main() -> None:
    """Add normalized identifiers and designations to every building row."""
    buildings = load_buildings()
    summaries = {
        bbl: designation_columns(normalize_building_designations(group.to_dict("records")))
        for bbl, group in buildings.groupby("bbl", sort=False, dropna=True)
    }

    def chunks():
        """Yield prepared building rows in manageable CSV batches."""
        for start in range(0, len(buildings), 5000):
            rows = []
            for record in buildings.iloc[start : start + 5000].to_dict("records"):
                summary = summaries.get(record["bbl"])
                if summary is None:
                    summary = designation_columns(normalize_building_designations([record]))
                rows.append(add_derived(record, {**identifier_columns(record), **summary}))
            yield pd.DataFrame(rows, dtype=object)

    output = REPO_ROOT / "data/datasets/prepared/lpc_buildings.csv"
    count = write_csv(chunks(), output)
    if count != len(buildings):
        raise ValueError("Preparation lost building rows")
    print(f"Prepared {count:,} buildings: {output}", flush=True)


if __name__ == "__main__":
    main()
