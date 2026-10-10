"""Write separate train, validation, and test CSVs."""

import argparse
from collections import Counter
from datetime import date

import pandas as pd

from data.csv_io import write_csv
from data.normalization.review_types import load_review_mapping
from data.normalization.worktypes import work_feature_tokens

from .config import REPO_ROOT
from .modeling_policy import SplitDates, default_split_dates, eligibility

PREPARED = REPO_ROOT / "data/datasets/prepared/lpc_permits.csv"
OUTPUTS = {
    "TRAIN": REPO_ROOT / "data/datasets/modeling/train.csv",
    "VALIDATION": REPO_ROOT / "data/datasets/modeling/validation.csv",
    "TEST": REPO_ROOT / "data/datasets/modeling/test.csv",
}


def iso_date(value: str) -> date:
    """Parse a command-line date in YYYY-MM-DD format."""
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Dates must use YYYY-MM-DD format") from None


def arguments() -> argparse.Namespace:
    """Read the requested train, validation, and test date boundaries."""
    defaults = default_split_dates()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-start", type=iso_date, default=defaults.train_start)
    parser.add_argument("--validation-start", type=iso_date, default=defaults.validation_start)
    parser.add_argument("--test-start", type=iso_date, default=defaults.test_start)
    parser.add_argument("--test-end", type=iso_date, default=defaults.test_end,
                        help="Exclusive end date for the test set")
    return parser.parse_args()


def model_row(record: dict) -> dict:
    """Use the same worktype conversion that a future proposal will use."""
    return {
        "review_type": record["review_type"],
        "feature_work_tokens": work_feature_tokens(record["worktypes"] or None),
        "feature_borough": record["borough_normalized"],
        "feature_borough_block": record["borough_block"],
        "feature_is_individual_landmark": record["is_individual_landmark"] or "UNKNOWN",
        "feature_is_historic_district": record["is_historic_district"] or "UNKNOWN",
        "feature_is_scenic_landmark": record["is_scenic_landmark"] or "UNKNOWN",
        "audit_docket": record["docket"],
        "audit_received_date": record["received_date_parsed"],
        "audit_decision_date": record["issue_date_parsed"],
        "audit_regulation_type": record["regulation_type"],
        "audit_worktypes": record["worktypes"],
        "audit_designation": record["lmnametype"],
        "audit_lot": record["lot"],
    }


def main() -> None:
    """Filter prepared permits and write the three modeling CSVs."""
    args = arguments()
    splits = SplitDates(
        train_start=args.train_start,
        validation_start=args.validation_start,
        test_start=args.test_start,
        test_end=args.test_end,
    )
    if load_review_mapping().state != "approved":
        raise ValueError("Approve the regulation_type mapping before building model data")

    docket_counts = pd.read_csv(
        PREPARED, usecols=["docket"], dtype=str, keep_default_na=False,
    )["docket"].value_counts()
    repeated_dockets = set(docket_counts[docket_counts > 1].index)
    rows = {split: [] for split in OUTPUTS}
    counts = Counter()

    for frame in pd.read_csv(PREPARED, dtype=str, keep_default_na=False, chunksize=5000):
        for record in frame.to_dict("records"):
            split, reason = eligibility(record, repeated_dockets, splits)
            counts.update([reason or "ELIGIBLE"])
            if reason:
                continue
            if record["review_type_mapping_status"] != "APPROVED":
                raise ValueError("Prepared permit labels are stale; run prepare_permits first")
            row = model_row(record)
            rows[split].append(row)
            counts.update([(split, row["review_type"])])

    empty_splits = [split.lower() for split in OUTPUTS if not rows[split]]
    if empty_splits:
        raise ValueError(f"The selected dates produced empty sets: {', '.join(empty_splits)}")

    for split, output in OUTPUTS.items():
        count = write_csv(pd.DataFrame(rows[split], dtype=object), output)
        print(f"{split.title()}: {count:,} rows in {output}")
    for key, value in sorted(counts.items(), key=lambda item: str(item[0])):
        print(f"{key}: {value:,}")


if __name__ == "__main__":
    main()
