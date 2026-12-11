"""Check an existing Vertex endpoint and record the model that served a prediction."""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
MODES = {"BALANCED", "HIGH_RECALL", "HIGH_PRECISION"}
PATHWAYS = {"STAFF", "COMMISSION_RISK"}


class CheckError(Exception):
    """A post-deployment check failed."""


def object_at(value, label):
    if not isinstance(value, dict):
        raise CheckError(f"{label} must be a JSON object")
    return value


def nonempty_string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise CheckError(f"{label} is missing")
    return value


def gcloud_json(*args):
    command = ["gcloud", "ai", *args, "--format=json", "--quiet"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CheckError(f"could not run {' '.join(command[:4])}: {exc}") from exc
    if result.returncode:
        raise CheckError(f"{' '.join(command[:4])} failed: {result.stderr.strip() or result.stdout.strip()}")
    try:
        return object_at(json.loads(result.stdout), "gcloud response")
    except json.JSONDecodeError as exc:
        raise CheckError(f"gcloud returned invalid JSON: {exc}") from exc


def validate_predictions(request, response):
    instances = request.get("instances")
    if not isinstance(instances, list) or not instances:
        raise CheckError("request must contain a nonempty instances array")
    parameters = object_at(request.get("parameters", {}), "request parameters")
    default_mode = parameters.get("operating_mode", "BALANCED")
    predictions = response.get("predictions")
    if not isinstance(predictions, list) or len(predictions) != len(instances):
        actual = len(predictions) if isinstance(predictions, list) else "none"
        raise CheckError(f"expected {len(instances)} predictions, got {actual}")
    for index, (instance, raw_prediction) in enumerate(zip(instances, predictions)):
        instance = object_at(instance, f"instance {index}")
        prediction = object_at(raw_prediction, f"prediction {index}")
        probability = prediction.get("commission_probability")
        if (
            isinstance(probability, bool)
            or not isinstance(probability, (int, float))
            or not math.isfinite(probability)
            or not 0 <= probability <= 1
        ):
            raise CheckError(f"prediction {index} has invalid commission_probability")
        threshold = prediction.get("threshold")
        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not math.isfinite(threshold)
            or not 0 <= threshold <= 1
        ):
            raise CheckError(f"prediction {index} has invalid threshold")
        pathway = prediction.get("predicted_pathway")
        if pathway not in PATHWAYS:
            raise CheckError(f"prediction {index} has unrecognized predicted_pathway")
        expected_pathway = "COMMISSION_RISK" if probability >= threshold else "STAFF"
        if pathway != expected_pathway:
            raise CheckError(f"prediction {index} pathway disagrees with probability and threshold")
        mode = prediction.get("operating_mode")
        if mode not in MODES or mode != instance.get("operating_mode", default_mode):
            raise CheckError(f"prediction {index} has unexpected operating_mode")
        nonempty_string(prediction.get("model_version"), f"prediction {index} model_version")
        nonempty_string(prediction.get("feature_schema_version"), f"prediction {index} feature_schema_version")
    return len(predictions)


def check(args):
    try:
        request = object_at(json.loads(args.request.read_text(encoding="utf-8")), "request")
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckError(f"cannot read request {args.request}: {exc}") from exc
    expected_endpoint = f"projects/{args.project}/locations/{args.region}/endpoints/{args.endpoint_id}"
    common = (f"--project={args.project}", f"--region={args.region}")
    endpoint = gcloud_json("endpoints", "describe", args.endpoint_id, *common)
    endpoint_name = endpoint.get("name")
    if not isinstance(endpoint_name, str) or not re.fullmatch(
        rf"projects/[^/]+/locations/{re.escape(args.region)}/endpoints/{re.escape(args.endpoint_id)}",
        endpoint_name,
    ):
        raise CheckError(f"endpoint identity does not match {expected_endpoint}")
    deployments = endpoint.get("deployedModels")
    split = endpoint.get("trafficSplit")
    if not isinstance(deployments, list) or not isinstance(split, dict):
        raise CheckError("endpoint has no deployed models with traffic")
    serving = {key: value for key, value in split.items() if isinstance(value, (int, float)) and value > 0}
    deployment_by_id = {item.get("id"): item for item in deployments if isinstance(item, dict)}
    if not serving or any(key not in deployment_by_id for key in serving):
        raise CheckError("endpoint has no ready deployed model receiving traffic")

    response = gcloud_json("endpoints", "predict", args.endpoint_id, *common, f"--json-request={args.request}")
    count = validate_predictions(request, response)
    deployed_id = response.get("deployedModelId")
    if deployed_id is None and len(serving) == 1:
        deployed_id = next(iter(serving))
    if deployed_id not in serving:
        raise CheckError("prediction did not identify a deployed model receiving traffic")
    deployment = deployment_by_id[deployed_id]
    model_resource = nonempty_string(deployment.get("model"), "deployed model resource")
    expected_prefix = endpoint_name.rsplit("/endpoints/", 1)[0] + "/models/"
    if not model_resource.startswith(expected_prefix):
        raise CheckError(f"deployed model resource is outside {args.project}/{args.region}")
    model_id = model_resource.removeprefix(expected_prefix).split("@")[0]
    version_id = nonempty_string(deployment.get("modelVersionId"), "deployed model version ID")
    if response.get("model") is not None:
        served_model = response["model"]
        if not isinstance(served_model, str) or served_model.split("@")[0] != model_resource.split("@")[0]:
            raise CheckError("prediction model does not match the deployed model")
    if response.get("modelVersionId") is not None and str(response["modelVersionId"]) != version_id:
        raise CheckError("prediction model version does not match the deployed version")
    model_arg = f"{model_id}@{version_id}"
    model = gcloud_json("models", "describe", model_arg, *common)
    model_name = model.get("name")
    if not isinstance(model_name, str) or model_name.split("@", 1)[0] != f"{expected_prefix}{model_id}":
        raise CheckError("model registry response does not match the deployed model")
    if str(model.get("versionId")) != version_id:
        raise CheckError("model registry version does not match the deployed version")
    image = nonempty_string(object_at(model.get("containerSpec"), "model containerSpec").get("imageUri"), "image URI")
    artifact = nonempty_string(model.get("artifactUri"), "model artifact URI")
    if not artifact.startswith("gs://"):
        raise CheckError("model artifact URI is not a GCS URI")
    evidence = {
        "status": "passed",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint": expected_endpoint,
        "deployed_model_id": deployed_id,
        "traffic_percent": serving[deployed_id],
        "model": model_resource,
        "model_version_id": version_id,
        "image_uri": image,
        "model_artifact_uri": artifact,
        "prediction_count": count,
    }
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--endpoint-id", required=True)
    parser.add_argument("--request", type=Path, default=ROOT / "model-deploy/request.json")
    parser.add_argument("--output", type=Path, help="write passing check evidence as JSON")
    args = parser.parse_args(argv)
    try:
        evidence = check(args)
        result = json.dumps(evidence, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(result, encoding="utf-8")
        print(result, end="")
    except (CheckError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
