"""Skip costly Vertex retraining until the two LPC source datasets change."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from google.api_core.exceptions import NotFound
from google.cloud import storage

DATASETS = {"permits": "dpm2-m9mq", "buildings": "gpmc-yuvp"}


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
    return marker


def write_marker(blob, sources: dict[str, int], run_id: str, *, initial: bool = False) -> None:
    marker = {"sources": validate_versions(sources), "run_id": run_id}
    blob.upload_from_string(
        json.dumps(marker, sort_keys=True) + "\n",
        content_type="application/json",
        **({"if_generation_match": 0} if initial else {}),
    )


def probe(blob, versions: dict[str, int]) -> tuple[bool, str]:
    """Establish a baseline without retraining, then detect changed row data."""
    marker = read_marker(blob)
    if marker is None:
        write_marker(blob, versions, "baseline", initial=True)
        return False, "No prior data marker; recorded the current baseline without training"
    changed = validate_versions(marker["sources"]) != validate_versions(versions)
    return changed, "LPC source data changed" if changed else "LPC source data is unchanged"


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
    args = parser.parse_args()

    blob = marker_blob(args.state_uri)
    if args.mode == "probe":
        versions = fetch_source_versions()
        changed, reason = probe(blob, versions)
        append_line("GITHUB_OUTPUT", f"changed={str(changed).lower()}")
        for name, value in versions.items():
            append_line("GITHUB_OUTPUT", f"{name}={value}")
        append_line("GITHUB_STEP_SUMMARY", "## LPC data change check")
        append_line("GITHUB_STEP_SUMMARY", f"- {reason}.")
        append_line("GITHUB_STEP_SUMMARY", f"- Permit rows updated at: `{versions['permits']}`.")
        append_line("GITHUB_STEP_SUMMARY", f"- Building rows updated at: `{versions['buildings']}`.")
        append_line("GITHUB_STEP_SUMMARY", f"- Vertex retraining: {'enabled' if changed else 'skipped'}.")
        print(reason)
    else:
        if not args.run_id:
            parser.error("record requires --run-id")
        write_marker(blob, validate_versions({"permits": args.permits, "buildings": args.buildings}), args.run_id)
        print(f"Recorded source versions processed by Vertex run {args.run_id}")


if __name__ == "__main__":
    main()
