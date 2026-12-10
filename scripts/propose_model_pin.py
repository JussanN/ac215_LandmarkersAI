#!/usr/bin/env python3
"""Prepare a reviewed release-lock candidate from a gated, checked model run."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deployment.scripts.release_inputs import LOCK_PATH, load_reviewed  # noqa: E402


def propose(gate_path: Path, check_path: Path, candidate_schema: Path, output_dir: Path) -> Path:
    lock, _, reviewed_schema = load_reviewed()
    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    check = json.loads(check_path.read_text(encoding="utf-8"))
    if gate.get("status") != "passed" or check.get("status") != "passed":
        raise ValueError("Both the run gate and endpoint prediction check must pass")
    if check.get("endpoint") != lock["vertex"]["endpoint"]:
        raise ValueError("Endpoint differs from the reviewed production endpoint")
    if check.get("traffic_percent") != 100:
        raise ValueError("The checked model must receive 100% of endpoint traffic")
    expected_artifact = str(gate.get("model_output_uri", "")).rstrip("/") + "/model/"
    if check.get("model_artifact_uri", "").rstrip("/") + "/" != expected_artifact:
        raise ValueError("Endpoint model artifact differs from the gated run")
    if json.loads(candidate_schema.read_text()) != json.loads(reviewed_schema.read_text()):
        raise ValueError("Candidate feature schema differs from the reviewed schema")
    image = check.get("image_uri", "")
    if not isinstance(image, str) or not re.search(r"(@sha256:[0-9a-f]{64}|:[0-9a-f]{40})$", image):
        raise ValueError("Endpoint check must identify a digest or source-commit image tag")
    for key in ("deployed_model_id", "model_version_id"):
        if not str(check.get(key, "")).isdigit():
            raise ValueError(f"Endpoint check lacks {key}")
    model_id = str(check.get("model", "")).rsplit("/", 1)[-1].split("@")[0]
    if not model_id.isdigit():
        raise ValueError("Endpoint check lacks registered model ID")

    lock["vertex"].update(
        deployed_model_id=str(check["deployed_model_id"]),
        registered_model_id=model_id,
        model_version=str(check["model_version_id"]),
    )
    output_dir.mkdir(parents=True, exist_ok=False)
    lock_path = output_dir / LOCK_PATH.name
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False), encoding="utf-8")
    (output_dir / reviewed_schema.name).write_bytes(reviewed_schema.read_bytes())
    (output_dir / "release-lock.sha256").write_text(
        hashlib.sha256(lock_path.read_bytes()).hexdigest() + "\n", encoding="utf-8"
    )
    load_reviewed(lock_path)
    return lock_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate-result", type=Path, required=True)
    parser.add_argument("--endpoint-check", type=Path, required=True)
    parser.add_argument("--candidate-schema", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(propose(args.gate_result, args.endpoint_check, args.candidate_schema, args.output_dir))


if __name__ == "__main__":
    main()
