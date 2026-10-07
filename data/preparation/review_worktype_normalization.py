"""Produce a development-only work-type review sample, without opening holdout phrases."""

import json
from data.csv_io import write_csv_snapshot
from data.normalization.worktypes import normalize_worktypes, to_prediction_features
from data.normalization.worktypes.configuration import PACKAGE_DIR, load_configuration
from data.query.csv_store import load_permits

from .config import REVIEW_DIR, load_config, select_normalization_development


def main() -> None:
    config = load_config()
    permits = load_permits()
    development = select_normalization_development(permits, config)
    taxonomy, _ = load_configuration()
    seed = taxonomy["seed"]
    if (permits.attrs["snapshot_id"] != seed["source_snapshot_id"]
            or config.normalization_development_start.isoformat() != seed["development_start"]
            or config.normalization_holdout_start.isoformat() != seed["development_end_exclusive"]):
        raise ValueError("Work-type release must be audited against the configured development snapshot/window")
    counts = development["worktypes"].value_counts(dropna=False)
    # Frequent values plus earlier rare values; do not consult holdout terminology.
    selected = list(counts.head(50).index)
    for raw in counts.tail(30).index:
        if raw not in selected:
            selected.append(raw)
    rows = []
    for raw in selected:
        result = normalize_worktypes(raw)
        features = to_prediction_features(result)
        assert result.model_dump() == normalize_worktypes(raw).model_dump()
        assert features == to_prediction_features(normalize_worktypes(raw))
        assert not any(key.startswith("administrative_") for key in features)
        rows.append({
            "worktypes_raw": raw, "development_frequency": int(counts.loc[raw]),
            "worktypes_normalized": result.worktypes_normalized,
            "canonical_categories": result.canonical_categories,
            "unknown_phrases": result.unknown_phrases,
            "administrative_flags": result.administrative_flags,
            "ambiguous": result.ambiguous,
            "structured_result": result.model_dump(mode="json"),
            "worktype_taxonomy_version": result.worktype_taxonomy_version,
            **features,
        })
    release = json.loads((PACKAGE_DIR / "release.json").read_text())
    output = REVIEW_DIR / "worktype_normalization_sample.csv"
    write_csv_snapshot(rows, output, source={
        "artifact": "Phase 3 development review; not training data or a holdout evaluation",
        "source_snapshot_id": permits.attrs["snapshot_id"],
        "development_start": seed["development_start"],
        "development_end_exclusive": seed["development_end_exclusive"],
        "development_rows": len(development),
        "holdout_inspected": False,
        "release": release,
        "selection": "50 most frequent and 30 least frequent raw values from development only",
    })
    print(f"Wrote {len(rows)} development review rows to {output}")
    print(f"Taxonomy {release['version']}; {len(rows[0]) - 9} scalar features; 2025 holdout untouched")


if __name__ == "__main__":
    main()
