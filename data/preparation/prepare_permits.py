"""Write the complete permit dataset with readable normalized columns."""

import pandas as pd

from data.csv_io import write_csv
from data.query.csv_store import load_permits

from .config import REPO_ROOT
from .transforms import prepared_permit


def main() -> None:
    """Add readable normalized columns to every permit row."""
    permits = load_permits()

    def chunks():
        """Yield prepared permit rows in manageable CSV batches."""
        for start in range(0, len(permits), 5000):
            records = permits.iloc[start : start + 5000].to_dict("records")
            yield pd.DataFrame([prepared_permit(record) for record in records], dtype=object)

    output = REPO_ROOT / "data/datasets/prepared/lpc_permits.csv"
    count = write_csv(chunks(), output)
    if count != len(permits):
        raise ValueError("Preparation lost permit rows")
    print(f"Prepared {count:,} permits: {output}", flush=True)


if __name__ == "__main__":
    main()
