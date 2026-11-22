#!/usr/bin/env python3
"""Locate the prior verified v1 schema or read it from the active Vertex registry."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PROJECT = "apcomp-215-508000"
REGION = "us-central1"
ENDPOINT = "9151433739828461568"
KNOWN_DEPLOYMENT = "1567923922173689856"
KNOWN_MODEL = "8718784710391627776"
KNOWN_VERSION = "1"
RESOURCE = f"projects/{PROJECT}/locations/{REGION}/endpoints/{ENDPOINT}"
TARGET = Path("var/milestone4/420-verified-schema.json")
FRONT = "facade_locations_front_facade"


def read_cloud(*args):
    result = subprocess.run(["gcloud", *args, f"--project={PROJECT}", "--quiet"],
                            capture_output=True, text=True, timeout=50)
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"gcloud {args[0]} failed.")
    return result.stdout


def schema_status(content):
    schema = json.loads(content)
    if not isinstance(schema, dict) or schema.get("schema_version") != "1.0.0":
        raise ValueError("Schema version differs from the MS4 adapter's tested version 1.0.0.")
    for key in ("categorical_features", "model_features", "work_tokens", "required_inputs"):
        if not isinstance(schema.get(key), list) or not schema[key] or not all(isinstance(item, str) for item in schema[key]):
            raise ValueError(f"Missing or invalid classifier schema field: {key}.")
    if schema.get("work_token_column") != "feature_work_tokens":
        raise ValueError("Unexpected model input column for work tokens.")
    vocabulary = schema["work_tokens"]
    features = schema["model_features"]
    if FRONT in vocabulary and FRONT in features:
        status = "front-facade token is accepted and is a trained model feature"
    elif FRONT in vocabulary:
        status = "front-facade token is accepted, but it is absent from trained model features"
    elif FRONT in features:
        raise ValueError("Front-facade token appears in trained features but is missing from the input vocabulary.")
    else:
        status = "front-facade token is outside the model vocabulary; full-case limitation expected"
    return f"{len(features)} trained features; {status}."


def registered_schema():
    flags = (f"--region={REGION}", "--format=json")
    ep = json.loads(read_cloud("ai", "endpoints", "describe", ENDPOINT, *flags))
    selected = [key for key, share in ep.get("trafficSplit", {}).items() if share]
    if selected != [KNOWN_DEPLOYMENT] or ep["trafficSplit"][KNOWN_DEPLOYMENT] != 100:
        raise ValueError("Endpoint traffic changed since the paired-case verification. Check the team's current deployment before using the previous schema.")
    item = next((m for m in ep.get("deployedModels", []) if str(m.get("id")) == KNOWN_DEPLOYMENT), {})
    model = item.get("model", "").rsplit("/", 1)[-1].split("@")[0]
    if model != KNOWN_MODEL or str(item.get("modelVersionId")) != KNOWN_VERSION:
        raise ValueError("The served model version changed since the 420 experiment. Confirm the new deployment before testing with the old adapter.")
    details = json.loads(read_cloud("ai", "models", "describe", f"{model}@{KNOWN_VERSION}", *flags))
    uri = details.get("artifactUri", "")
    if str(details.get("versionId")) != KNOWN_VERSION or not uri.startswith("gs://"):
        raise ValueError("Missing artifact URI or mismatched version on the registered model.")
    return read_cloud("storage", "cat", uri.rstrip("/") + "/feature_schema.json")


def write_atomic(target, content):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as stage:
        stage.write(content)
    try:
        os.replace(stage.name, target)
    finally:
        Path(stage.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Recheck deployment metadata and schema through gcloud; never runs a prediction.")
    args = parser.parse_args()
    if os.environ.get("ENDPOINT_NAME", RESOURCE) != RESOURCE:
        raise ValueError("ENDPOINT_NAME selects a different endpoint from the 420 experiment. Use a matching model schema.")
    if TARGET.is_file() and not args.refresh:
        print("Using the on-disk schema previously verified for the 420 case.")
        print(schema_status(TARGET.read_text()))
        return
    print("Reading the deployed model and schema from GCP. No prediction or generation request will be made.", flush=True)
    content = registered_schema()
    status = schema_status(content)
    if TARGET.is_file() and json.loads(TARGET.read_text()) != json.loads(content):
        raise ValueError("The GCS artifact differs from the previously verified local schema. The local file was preserved. Compare the files before repeating the study.")
    if not TARGET.is_file():
        write_atomic(TARGET, content)
    print(f"Vertex model {KNOWN_MODEL}@{KNOWN_VERSION}; verified schema at {TARGET}.")
    print(status)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
