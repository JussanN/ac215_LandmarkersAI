#!/usr/bin/env python3
"""Gate one completed Vertex training run using its own metrics and lineage."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys


THRESHOLDS = {
    "validation_pr_auc": 0.30,
    "development_test_pr_auc": 0.30,
    "development_test_commission_recall": 0.55,
}


class GateError(ValueError):
    """A run cannot be promoted because its evidence is missing or invalid."""


def read_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError(f"Cannot read {label}: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise GateError(f"{label} must be a JSON object")
    return value


def required_string(value: dict, key: str, label: str) -> str:
    field = value.get(key)
    if not isinstance(field, str) or not field.strip():
        raise GateError(f"{label}.{key} is missing")
    return field


def check_run(evaluation: Path, metadata: Path, manifest: Path, run_record: Path, run_id: str) -> dict:
    record = read_object(run_record, "pipeline run record")
    details = read_object(metadata, "training run metadata")
    metrics = read_object(evaluation, "evaluation summary")
    dataset = read_object(manifest, "dataset manifest")

    if required_string(record, "run_id", "pipeline run record") != run_id:
        raise GateError("Pipeline run ID does not match the requested run")
    if required_string(details, "run_id", "training run metadata") != run_id:
        raise GateError("Training run ID does not match the requested run")
    pipeline_job = required_string(record, "pipeline_job", "pipeline run record")
    dataset_uri = required_string(record, "dataset_uri", "pipeline run record")
    output_uri = required_string(record, "model_output_uri", "pipeline run record")
    trainer_version = required_string(record, "trainer_version", "pipeline run record")
    if details.get("dataset_uri") != dataset_uri:
        raise GateError("Training dataset URI differs from the submitted pipeline")
    if details.get("model_output_uri") != output_uri.rstrip("/") + "/model/":
        raise GateError("Model output URI differs from the submitted pipeline")
    if details.get("trainer_version") != trainer_version:
        raise GateError("Trainer version differs from the submitted pipeline")
    if details.get("dataset_manifest_sha256") != hashlib.sha256(manifest.read_bytes()).hexdigest():
        raise GateError("Training dataset manifest hash does not match the downloaded manifest")
    if details.get("dataset_manifest_git_commit") != dataset.get("git_commit"):
        raise GateError("Training dataset manifest commit does not match the downloaded manifest")

    observed = {}
    for name, minimum in THRESHOLDS.items():
        value = metrics.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise GateError(f"{name} is missing or nonfinite")
        observed[name] = value
        if value < minimum:
            raise GateError(f"{name}={value:.4f} is below {minimum:.2f}")

    return {
        "status": "passed",
        "run_id": run_id,
        "pipeline_job": pipeline_job,
        "dataset_uri": dataset_uri,
        "dataset_manifest_sha256": details["dataset_manifest_sha256"],
        "model_output_uri": output_uri,
        "trainer_version": trainer_version,
        "metrics": observed,
        "minimums": THRESHOLDS,
        "development_test_note": "2025 is a development test, not an untouched holdout",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--dataset-manifest", type=Path, required=True)
    parser.add_argument("--run-record", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = check_run(args.evaluation, args.metadata, args.dataset_manifest, args.run_record, args.run_id)
        exit_code = 0
    except GateError as exc:
        result = {"status": "failed", "run_id": args.run_id, "reason": str(exc), "minimums": THRESHOLDS}
        exit_code = 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
