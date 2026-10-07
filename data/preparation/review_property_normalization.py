"""Generate Phase 2 review artifacts: python -m data.preparation.review_property_normalization."""

import json
from collections import Counter

from data.csv_io import file_hash, write_csv_snapshot
from data.normalization.dates import normalize_date
from data.normalization.designations import (
    normalize_building_designations, normalize_permit_designations,
)
from data.normalization.identifiers import normalize_identifiers
from data.normalization.review_types import load_review_mapping, normalize_review_type
from data.query.csv_store import load_buildings, load_permits

from .config import (
    ABSOLUTE_MODELING_FLOOR, REPO_ROOT, REVIEW_DIR, load_config, normalization_cohort,
    select_normalization_development,
)

PERMIT_FIELDS = [
    "docket", "address", "borough", "block", "lot", "bbl", "lmnametype",
    "received_date", "issue_date", "expiration_date", "regulation_type",
]
BUILDING_FIELDS = ["bin", "bbl", "borough", "block", "lot", "des_addres", "lm_orig", "lm_new", "hist_dist"]


def _review_row(record, designation, source, snapshot, example):
    row = {"source_dataset": source, "source_snapshot_id": snapshot, "example": example, **record}
    identifiers = normalize_identifiers(
        record.get("borough"), record.get("block"), record.get("lot"), record.get("bbl"),
    ).model_dump(mode="json")
    for field, value in identifiers.items():
        row[f"{field}_normalized" if field in {"borough", "block", "lot", "bbl"} else field] = value
    row.update(designation.model_dump(mode="json"))
    if source != "buildings":
        config = load_config()
        for field in ("received_date", "issue_date", "expiration_date"):
            parsed = normalize_date(record.get(field))
            values = parsed.model_dump(mode="json")
            row[f"{field}_parsed"] = values["parsed_date"]
            row[f"{field}_datetime_parsed"] = values["parsed_datetime"]
            row[f"{field}_parse_status"] = values["parse_status"]
            if field == "received_date":
                row["normalization_cohort"] = normalization_cohort(parsed.parsed_date, config)
        row.update(normalize_review_type(record.get("regulation_type")).model_dump(mode="json"))
    return row


def _cohort_manifest(permits, buildings, config):
    parsed = {value: normalize_date(value) for value in permits["received_date"].unique()}
    cohorts, months, years, statuses = Counter(), Counter(), Counter(), Counter()
    valid_dates = []
    for value in permits["received_date"]:
        result = parsed[value]
        received = result.parsed_date
        statuses[result.parse_status] += 1
        cohorts[normalization_cohort(received, config)] += 1
        if received is not None:
            valid_dates.append(received)
            years[str(received.year)] += 1
            if config.normalization_holdout_start <= received < config.normalization_holdout_end:
                months[str(received.month)] += 1
    if set(months) != {str(month) for month in range(1, 13)}:
        raise ValueError("Reserved holdout lacks received records in one or more months")
    if max(valid_dates) < config.normalization_holdout_end:
        raise ValueError("Snapshot does not extend beyond the reserved calendar year")
    development = select_normalization_development(permits, config)
    development_dates = [parsed[value].parsed_date for value in development["received_date"].unique()]
    assert all(config.normalization_development_start <= value < config.normalization_holdout_start
               for value in development_dates)
    return {
        "version": "1.0.0", "config": config.model_dump(mode="json"),
        "absolute_modeling_floor": ABSOLUTE_MODELING_FLOOR.isoformat(),
        "end_boundaries": "exclusive",
        "source_snapshots": {"permits": permits.attrs["snapshot_id"], "buildings": buildings.attrs["snapshot_id"]},
        "received_date_min": min(valid_dates).isoformat(), "received_date_max": max(valid_dates).isoformat(),
        "received_date_parse_counts": dict(statuses), "received_year_counts": dict(sorted(years.items())),
        "cohort_counts": dict(cohorts), "holdout_month_counts": dict(sorted(months.items(), key=lambda item: int(item[0]))),
        "holdout_selection": "2025 is a completed calendar year with records in all 12 months; the snapshot extends into 2026. This checks temporal coverage, not proof that the source contains every application.",
        "development_row_count": len(development),
        "worktypes_inspected": False,
        "purpose": "Normalization quality only; not an approved model train/validation/test split.",
    }


def main() -> None:
    config = load_config()
    permits, buildings = load_permits(), load_buildings()
    mapping = load_review_mapping()
    counts = permits["regulation_type"].dropna().value_counts().to_dict()
    mapped_counts = {entry.source_value: entry.observed_count for entry in mapping.entries}
    if mapping.source_snapshot_id != permits.attrs["snapshot_id"] or counts != mapped_counts:
        raise ValueError("Draft review mapping must be audited against this permit snapshot")
    manifest = _cohort_manifest(permits, buildings, config)

    # One real example per observed type combination/status, borough, and review category.
    selected, seen = {}, set()
    for index, record in permits.drop_duplicates("lmnametype").iterrows():
        value = record["lmnametype"]
        result = normalize_permit_designations(value)
        key = (tuple(result.designation_types), result.designation_parse_status)
        if key not in seen:
            selected[index] = "designation coverage"
            seen.add(key)
    for field in ("regulation_type", "borough"):
        for index in permits.drop_duplicates(field).index:
            selected.setdefault(index, f"{field} coverage")
    rows = []
    for index, example in selected.items():
        record = {field: permits.loc[index].get(field) for field in PERMIT_FIELDS}
        row = _review_row(record, normalize_permit_designations(record["lmnametype"]),
                          "permits", permits.attrs["snapshot_id"], example)
        row["source_row_index"] = int(index)
        rows.append(row)

    building_examples = buildings.drop_duplicates(["hist_dist"]).head(3).index.tolist()
    for label in ("Individual Landmark", "Scenic Landmark"):
        indices = buildings.index[buildings["hist_dist"].eq(label)]
        if len(indices):
            building_examples.append(indices[0])
    combined = buildings.index[
        buildings["lm_orig"].ne("0") & ~buildings["hist_dist"].isin(["Individual Landmark", "Scenic Landmark"])
    ]
    if len(combined):
        building_examples.append(combined[0])
    for index in dict.fromkeys(building_examples):
        record = {field: buildings.loc[index].get(field) for field in BUILDING_FIELDS}
        # Source-exact BBL grouping retains every matching building/designation row.
        matching = buildings.loc[buildings["bbl"].eq(record["bbl"]), BUILDING_FIELDS].to_dict("records")
        row = _review_row(record, normalize_building_designations(matching),
                          "buildings", buildings.attrs["snapshot_id"], "all matching BBL records")
        row["building_designation_records"] = matching
        row["source_row_index"] = int(index)
        rows.append(row)

    # Explicitly marked examples cover invalid inputs that are absent from the raw dates.
    examples = [
        ("Manhattan", "001054", "0001", "Example: Individual Landmark", "2019-01-01"),
        ("MN", "1054", "1", "Example District: Historic District", "2024-12-31"),
        ("1", "1054", "1", "Example: Individual Landmark, District: Historic District", "2025-01-01"),
        ("bk", "0002", "0010", "Park: Scenic Landmark", "2025-12-31"),
        ("Brooklyn", "2", "10", "Lobby: Interior Landmark", "2026-01-01"),
        (None, None, None, None, None),
        ("Unknown borough", "12x", "0000", "Malformed text", "not a date"),
    ]
    example_bbls = ["1010540001", "1010540001", "1010540001", "3000020010", "3000020010", None, None]
    for (borough, block, lot, designation, received), bbl in zip(examples, example_bbls):
        record = dict.fromkeys(PERMIT_FIELDS)
        record.update(borough=borough, block=block, lot=lot, bbl=bbl,
                      lmnametype=designation, received_date=received)
        rows.append(_review_row(record, normalize_permit_designations(designation),
                                "synthetic", None, "manual example; not a source record"))

    manifest["normalization_versions"] = {
        "designation": rows[0]["designation_mapping_version"], "review_type": mapping.version,
        "review_mapping_state": mapping.state,
        "designation_config_sha256": file_hash(REPO_ROOT / "data/normalization/designation_mapping.json"),
        "review_mapping_sha256": file_hash(REPO_ROOT / "data/normalization/review_type_mapping.json"),
    }
    write_csv_snapshot(rows, REVIEW_DIR / "property_normalization_sample.csv", source={
        "artifact": "Phase 2 review sample; not a training dataset",
        "selection": "One example per designation combination/status, borough, and review category; building BBL groups; seven explicitly marked synthetic inputs.",
        "source_snapshots": manifest["source_snapshots"],
        "normalization_versions": manifest["normalization_versions"],
    })
    (REVIEW_DIR / "normalization_cohorts.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote {len(rows)} review rows to {REVIEW_DIR / 'property_normalization_sample.csv'}")
    print(f"Development: {manifest['development_row_count']:,} rows, 2019–2024")
    print(f"Reserved normalization holdout: {manifest['cohort_counts']['NORMALIZATION_HOLDOUT']:,} rows, 2025")
    print(f"Draft mapping: {len(mapping.entries)} source categories; training labels remain unavailable")


if __name__ == "__main__":
    main()
