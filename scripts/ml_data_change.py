"""Start monthly retraining only after enough new eligible permits accrue."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from google.api_core.exceptions import NotFound
from google.cloud import storage

from data.ingestion.config import PERMIT_API_URL, PERMIT_WHERE
from data.ingestion.socrata_client import fetch_dataset
from data.preparation.modeling_policy import eligibility
from data.preparation.transforms import prepared_permit
from modeling.retraining_schedule import INITIAL_TRAIN_END, rolling_splits

DATASETS = {"permits": "dpm2-m9mq", "buildings": "gpmc-yuvp"}
MIN_NEW_PERMITS = 500
MIN_NEW_COMMISSION = 10


def validate_versions(values: dict) -> dict[str, int]:
    if set(values) != set(DATASETS):
        raise ValueError("Expected permit and building source versions")
    versions = {}
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"Invalid {name} rowsUpdatedAt value: {value!r}")
        versions[name] = value
    return versions


def fetch_source_versions(open_url=urlopen) -> dict[str, int]:
    """Read the data-row update time, not the view metadata edit time."""
    versions = {}
    for name, dataset_id in DATASETS.items():
        request = Request(
            f"https://data.cityofnewyork.us/api/views/{dataset_id}.json",
            headers={"User-Agent": "LandmarkersAI-ML-data-check/1.0"},
        )
        with open_url(request, timeout=30) as response:
            metadata = json.load(response)
        if metadata.get("id") != dataset_id:
            raise ValueError(f"Unexpected metadata ID for {name}")
        versions[name] = metadata.get("rowsUpdatedAt")
    return validate_versions(versions)


def marker_blob(uri: str):
    if not uri.startswith("gs://") or "/" not in uri[5:]:
        raise ValueError("Data marker must be a GCS object URI")
    bucket, key = uri[5:].split("/", 1)
    if not bucket or not key:
        raise ValueError("Data marker must name a bucket and object")
    return storage.Client().bucket(bucket).blob(key)


def read_marker(blob) -> dict | None:
    try:
        marker = json.loads(blob.download_as_bytes())
    except NotFound:
        return None
    if not isinstance(marker, dict):
        raise ValueError("Data marker must be a JSON object")
    validate_versions(marker.get("sources", {}))
    if "train_end" in marker:
        date.fromisoformat(marker["train_end"])
    return marker


def write_marker(blob, sources: dict[str, int], run_id: str, train_end: date) -> None:
    marker = {"sources": validate_versions(sources), "run_id": run_id, "train_end": train_end.isoformat()}
    blob.upload_from_string(
        json.dumps(marker, sort_keys=True) + "\n",
        content_type="application/json",
    )


def count_new_eligible(records: list[dict], since: date, as_of: date) -> tuple[int, int]:
    """Count newly trainable labeled permits using the pipeline's eligibility policy."""
    splits = rolling_splits(as_of)
    if since > splits.validation_start:
        raise ValueError("Last training cutoff is after the current training window")
    prepared = [prepared_permit(record) for record in records]
    dockets = Counter(row.get("docket") for row in prepared)
    repeated = {docket for docket, count in dockets.items() if count > 1}
    permits = commission = 0
    for row in prepared:
        received = row.get("received_date_parsed")
        if not received or not since <= date.fromisoformat(received) < splits.validation_start:
            continue
        split, reason = eligibility(row, repeated, splits)
        if split == "TRAIN" and not reason:
            permits += 1
            commission += row["review_type"] == "COMMISSION"
    return permits, commission


def probe(blob, versions: dict[str, int], records: list[dict], as_of: date) -> tuple[bool, str, int, int]:
    """Check a complete source snapshot against the last successfully trained cutoff."""
    marker = read_marker(blob)
    since = date.fromisoformat(marker["train_end"]) if marker and "train_end" in marker else INITIAL_TRAIN_END
    permits, commission = count_new_eligible(records, since, as_of)
    ready = permits >= MIN_NEW_PERMITS and commission >= MIN_NEW_COMMISSION
    reason = (
        f"{permits} newly eligible training permits and {commission} Commission cases "
        f"since {since}; {'retraining enabled' if ready else 'waiting for 500 permits and 10 Commission cases'}"
    )
    return ready, reason, permits, commission


def append_line(environment_name: str, line: str) -> None:
    if path := os.environ.get(environment_name):
        with Path(path).open("a", encoding="utf-8") as target:
            print(line, file=target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("probe", "record"))
    parser.add_argument("--state-uri", required=True)
    parser.add_argument("--permits", type=int)
    parser.add_argument("--buildings", type=int)
    parser.add_argument("--run-id")
    parser.add_argument("--as-of-date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    blob = marker_blob(args.state_uri)
    if args.mode == "probe":
        versions = fetch_source_versions()
        records = fetch_dataset(PERMIT_API_URL, where=PERMIT_WHERE)
        ready, reason, permits, commission = probe(blob, versions, records, args.as_of_date)
        append_line("GITHUB_OUTPUT", f"changed={str(ready).lower()}")
        append_line("GITHUB_OUTPUT", f"as_of={args.as_of_date.isoformat()}")
        append_line("GITHUB_OUTPUT", f"train_end={rolling_splits(args.as_of_date).validation_start.isoformat()}")
        for name, value in versions.items():
            append_line("GITHUB_OUTPUT", f"{name}={value}")
        append_line("GITHUB_STEP_SUMMARY", "## LPC data change check")
        append_line("GITHUB_STEP_SUMMARY", f"- {reason}.")
        append_line("GITHUB_STEP_SUMMARY", f"- Permit rows updated at: `{versions['permits']}`.")
        append_line("GITHUB_STEP_SUMMARY", f"- Building rows updated at: `{versions['buildings']}`.")
        append_line(
            "GITHUB_STEP_SUMMARY",
            f"- New eligible training permits: {permits}; Commission cases: {commission}.",
        )
        append_line("GITHUB_STEP_SUMMARY", f"- Vertex retraining: {'enabled' if ready else 'skipped'}.")
        print(reason)
    else:
        if not args.run_id:
            parser.error("record requires --run-id")
        write_marker(
            blob,
            validate_versions({"permits": args.permits, "buildings": args.buildings}),
            args.run_id,
            rolling_splits(args.as_of_date).validation_start,
        )
        print(f"Recorded training cutoff for Vertex run {args.run_id}")


if __name__ == "__main__":
    main()
