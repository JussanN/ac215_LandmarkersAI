"""Small release checks for the shared LPC datasets.

The source data may legitimately contain missing or repeated identifiers.  This
module reports those conditions while rejecting broken files, incompatible
prepared outputs, and invalid normalized-date fields.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

import pandas as pd


class DataValidationError(ValueError):
    """Raised when a shared-data candidate is not safe to publish."""


RAW_PERMIT_COLUMNS = {"received_date", "address", "block", "lot", "borough"}
RAW_BUILDING_COLUMNS = {"block", "lot", "borough"}
PREPARED_PERMIT_COLUMNS = RAW_PERMIT_COLUMNS | {
    "docket",
    "received_date_parsed",
    "received_date_parse_status",
    "issue_date_parsed",
    "issue_date_parse_status",
    "borough_status",
    "block_status",
    "review_type",
    "review_type_mapping_status",
    "assigned_labels",
    "normalization_cohort",
}
PREPARED_BUILDING_COLUMNS = RAW_BUILDING_COLUMNS | {
    "borough_normalized",
    "block_normalized",
    "lot_normalized",
    "borough_status",
    "block_status",
    "lot_status",
    "designation_parse_status",
}
DATE_STATUS_COLUMNS = (
    ("received_date_parsed", "received_date_parse_status"),
    ("issue_date_parsed", "issue_date_parse_status"),
)
VALID_DATE_STATUSES = {"VALID", "MISSING", "INVALID"}
REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class SharedDataPaths:
    """Filesystem locations for one complete shared-data candidate."""

    raw_permits: Path
    raw_buildings: Path
    prepared_permits: Path
    prepared_buildings: Path
    rules_pdf: Path


@dataclass(frozen=True)
class DatasetSummary:
    """Small, reviewable facts about a validated CSV."""

    rows: int
    columns: int
    missing_identifiers: int = 0
    duplicate_identifiers: int = 0


def _read_csv(path: Path, required: set[str]) -> pd.DataFrame:
    """Read a non-empty CSV after checking its contract columns."""
    if not path.is_file():
        raise DataValidationError(f"Missing dataset: {path}")
    header = pd.read_csv(path, nrows=0)
    missing = required - set(header.columns)
    if missing:
        names = ", ".join(sorted(missing))
        raise DataValidationError(f"{path} is missing required columns: {names}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if frame.empty:
        raise DataValidationError(f"{path} is empty")
    return frame


def _identifier_summary(frame: pd.DataFrame, columns: tuple[str, ...]) -> tuple[int, int]:
    """Return missing and duplicate counts without assuming source uniqueness."""
    values = frame.loc[:, columns].fillna("").astype(str).apply(
        lambda row: tuple(value.strip() for value in row), axis=1
    )
    complete = values.map(lambda value: all(value))
    missing = int((~complete).sum())
    duplicate = int(values[complete].duplicated(keep=False).sum())
    return missing, duplicate


def _validate_normalized_dates(path: Path, frame: pd.DataFrame) -> None:
    """Ensure date parser status and parsed date agree for each prepared row."""
    for date_column, status_column in DATE_STATUS_COLUMNS:
        statuses = set(frame[status_column])
        invalid_statuses = statuses - VALID_DATE_STATUSES
        if invalid_statuses:
            names = ", ".join(sorted(invalid_statuses))
            raise DataValidationError(f"{path} has invalid {status_column} values: {names}")

        parsed = frame[date_column].fillna("").str.strip()
        valid = frame[status_column].eq("VALID")
        if parsed[~valid].ne("").any():
            raise DataValidationError(
                f"{path} has {date_column} values without a VALID {status_column}"
            )
        if parsed[valid].eq("").any():
            raise DataValidationError(
                f"{path} has VALID {status_column} values without {date_column}"
            )
        if valid.any() and pd.to_datetime(parsed[valid], format="%Y-%m-%d", errors="coerce").isna().any():
            raise DataValidationError(f"{path} has invalid normalized {date_column} values")


def _validate_pdf(path: Path) -> int:
    """Check that the rules source is a non-empty PDF without another dependency."""
    if not path.is_file():
        raise DataValidationError(f"Missing rules PDF: {path}")
    size = path.stat().st_size
    if size == 0 or not path.read_bytes()[:5].startswith(b"%PDF-"):
        raise DataValidationError(f"Rules source is not a non-empty PDF: {path}")
    return size


def validate_shared_data(paths: SharedDataPaths) -> dict[str, dict[str, int]]:
    """Validate one shared-data candidate and return concise review metrics.

    This function does not mutate datasets, DVC pointers, or cloud storage.
    Duplicate permits/buildings are reported, not rejected, because the current
    source data and model policy intentionally handle them differently.
    """
    raw_permits = _read_csv(paths.raw_permits, RAW_PERMIT_COLUMNS)
    raw_buildings = _read_csv(paths.raw_buildings, RAW_BUILDING_COLUMNS)
    prepared_permits = _read_csv(paths.prepared_permits, PREPARED_PERMIT_COLUMNS)
    prepared_buildings = _read_csv(paths.prepared_buildings, PREPARED_BUILDING_COLUMNS)

    if len(raw_permits) != len(prepared_permits):
        raise DataValidationError("Prepared permits do not preserve the raw permit row count")
    if len(raw_buildings) != len(prepared_buildings):
        raise DataValidationError("Prepared buildings do not preserve the raw building row count")
    _validate_normalized_dates(paths.prepared_permits, prepared_permits)

    permit_missing, permit_duplicates = _identifier_summary(prepared_permits, ("docket",))
    building_missing, building_duplicates = _identifier_summary(
        prepared_buildings, ("borough_normalized", "block_normalized", "lot_normalized")
    )
    report = {
        "raw_permits": DatasetSummary(len(raw_permits), len(raw_permits.columns)),
        "raw_buildings": DatasetSummary(len(raw_buildings), len(raw_buildings.columns)),
        "prepared_permits": DatasetSummary(
            len(prepared_permits), len(prepared_permits.columns), permit_missing, permit_duplicates
        ),
        "prepared_buildings": DatasetSummary(
            len(prepared_buildings), len(prepared_buildings.columns), building_missing, building_duplicates
        ),
        "rules_pdf": {"bytes": _validate_pdf(paths.rules_pdf)},
    }
    return {
        name: asdict(summary) if isinstance(summary, DatasetSummary) else summary
        for name, summary in report.items()
    }


def default_shared_data_paths() -> SharedDataPaths:
    """Return the ordinary repository locations used by the shared runner."""
    datasets = REPO_ROOT / "data/datasets"
    return SharedDataPaths(
        raw_permits=datasets / "raw/lpc_permits.csv",
        raw_buildings=datasets / "raw/lpc_buildings.csv",
        prepared_permits=datasets / "prepared/lpc_permits.csv",
        prepared_buildings=datasets / "prepared/lpc_buildings.csv",
        rules_pdf=datasets / "rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf",
    )


def main() -> None:
    """Validate the shared runner's current files before a DVC snapshot."""
    report = validate_shared_data(default_shared_data_paths())
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
