#!/usr/bin/env python3
"""Switch a staged Vertex model to production, verify prediction, or restore traffic."""

import argparse
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from google.cloud import aiplatform

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deployment.scripts.release_inputs import LOCK_PATH, load_reviewed  # noqa: E402
from scripts.check_model_endpoint import check as check_endpoint  # noqa: E402


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def active_split(endpoint) -> dict:
    return {str(key): int(value) for key, value in endpoint.traffic_split.items() if value > 0}


def promote(args) -> dict:
    lock, _, _ = load_reviewed(args.lock)
    gate = read_json(args.gate_result)
    staged = read_json(args.deployment_record)
    endpoint_name = lock["vertex"]["endpoint"]
    candidate = str(staged.get("deployed_model_id", ""))
    if gate.get("status") != "passed" or not candidate.isdigit():
        raise ValueError("A passing gate and staged deployed model ID are required")
    if staged.get("endpoint") != endpoint_name or staged.get("traffic_percentage") != 0:
        raise ValueError("Candidate was not staged at zero traffic on the reviewed endpoint")
    if not re.search(r"(@sha256:[0-9a-f]{64}|:[0-9a-f]{40})$", args.image_uri):
        raise ValueError("Serving image must use a digest or source-commit tag")
    aiplatform.init(project=lock["project"], location=lock["region"])
    endpoint = aiplatform.Endpoint(endpoint_name)
    old_split = active_split(endpoint)
    old_id = str(lock["vertex"]["deployed_model_id"])
    if old_split != {old_id: 100}:
        raise ValueError("Live traffic differs from the reviewed production model")
    if candidate not in {item.id for item in endpoint.list_models()}:
        raise ValueError("Staged model is absent from the endpoint")
    rollback = {"endpoint": endpoint_name, "candidate_deployed_model_id": candidate, "prior_split": old_split}
    write_json(args.rollback_record, rollback)

    try:
        endpoint.update(traffic_split={candidate: 100})
        evidence = check_endpoint(
            SimpleNamespace(
                project=lock["project"],
                region=lock["region"],
                endpoint_id=endpoint_name.rsplit("/", 1)[-1],
                request=args.request,
            )
        )
        expected_artifact = str(gate.get("model_output_uri", "")).rstrip("/") + "/model/"
        if str(evidence["deployed_model_id"]) != candidate:
            raise ValueError("Prediction did not use the staged model")
        if evidence["model_artifact_uri"].rstrip("/") + "/" != expected_artifact:
            raise ValueError("Prediction model artifact differs from the gated run")
        if evidence["image_uri"] != args.image_uri:
            raise ValueError("Prediction model image differs from the published serving image")
        if evidence["traffic_percent"] != 100:
            raise ValueError("Candidate did not receive 100% of traffic")
        write_json(args.endpoint_check, evidence)
        return evidence
    except Exception:
        endpoint.update(traffic_split=old_split)
        raise


def rollback(record: Path, lock_path: Path = LOCK_PATH) -> None:
    data = read_json(record)
    lock, _, _ = load_reviewed(lock_path)
    if data.get("endpoint") != lock["vertex"]["endpoint"]:
        raise ValueError("Rollback endpoint differs from the reviewed endpoint")
    candidate = str(data.get("candidate_deployed_model_id", ""))
    prior = data.get("prior_split")
    if not candidate.isdigit() or prior != {str(lock["vertex"]["deployed_model_id"]): 100}:
        raise ValueError("Rollback record differs from the reviewed prior model")
    aiplatform.init(project=lock["project"], location=lock["region"])
    endpoint = aiplatform.Endpoint(data["endpoint"])
    current = active_split(endpoint)
    if current not in (prior, {candidate: 100}):
        raise ValueError("Live traffic changed after promotion; refusing stale rollback")
    if current != prior:
        endpoint.update(traffic_split=prior)
    if candidate in {item.id for item in endpoint.list_models()}:
        endpoint.undeploy(candidate, traffic_split=prior)


def cleanup_staged(deployment_record: Path, lock_path: Path = LOCK_PATH) -> None:
    staged = read_json(deployment_record)
    lock, _, _ = load_reviewed(lock_path)
    candidate = str(staged.get("deployed_model_id", ""))
    if staged.get("endpoint") != lock["vertex"]["endpoint"] or staged.get("traffic_percentage") != 0:
        raise ValueError("Staged deployment differs from the reviewed endpoint")
    if not candidate.isdigit() or candidate == str(lock["vertex"]["deployed_model_id"]):
        raise ValueError("Staged deployment has no separate candidate model")
    aiplatform.init(project=lock["project"], location=lock["region"])
    endpoint = aiplatform.Endpoint(staged["endpoint"])
    prior = {str(lock["vertex"]["deployed_model_id"]): 100}
    if active_split(endpoint) != prior:
        raise ValueError("Live traffic changed; refusing to clean up staged model")
    if candidate in {item.id for item in endpoint.list_models()}:
        endpoint.undeploy(candidate, traffic_split=prior)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("promote", "rollback", "cleanup"))
    parser.add_argument("--gate-result", type=Path)
    parser.add_argument("--deployment-record", type=Path)
    parser.add_argument("--rollback-record", type=Path)
    parser.add_argument("--lock", type=Path, default=LOCK_PATH)
    parser.add_argument("--endpoint-check", type=Path)
    parser.add_argument("--image-uri")
    parser.add_argument("--request", type=Path, default=Path("model-deploy/request.json"))
    args = parser.parse_args()
    if args.mode == "promote":
        if not all(
            (args.gate_result, args.deployment_record, args.rollback_record, args.endpoint_check, args.image_uri)
        ):
            parser.error("Promotion requires gate, deployment, endpoint-check, and image inputs")
        print(json.dumps(promote(args), indent=2))
    elif args.mode == "rollback":
        if not args.rollback_record:
            parser.error("Rollback requires --rollback-record")
        rollback(args.rollback_record, args.lock)
        print("Prior production traffic restored")
    else:
        if not args.deployment_record:
            parser.error("Cleanup requires --deployment-record")
        cleanup_staged(args.deployment_record, args.lock)
        print("Unused staged model removed")


if __name__ == "__main__":
    main()
