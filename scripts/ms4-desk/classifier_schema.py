#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Describe how this helper locates the actual deployed model schema.
"""Locate the prior verified v1 schema or read it from the active Vertex registry."""
# Parse CLI options and generate usage text for this check.
import argparse

# Encode and decode the structured request, model or evidence payloads used below.
import json

# Read the endpoint override and atomically publish a verified schema.
import os

# Resolve artifact and service paths with filesystem-aware operations.
from pathlib import Path

# Run gcloud metadata and artifact reads with a deadline and captured diagnostics.
import subprocess

# Send cloud and schema-validation failures to the launching shell.
import sys

# Stage the verified schema on the target filesystem before atomic replacement.
import tempfile

import shutil

# Select the shared GCP project for registry reads.
PROJECT = "apcomp-215-508000"
# Select the region that hosts the verified classifier.
REGION = "us-central1"
# Identify the endpoint used by the paired-door experiment.
ENDPOINT = "5100498651566833664"
# Pin the deployment that received the comparison requests.
KNOWN_DEPLOYMENT = "777032014174879744"
# Pin the registered model associated with that deployment.
KNOWN_MODEL = "4633984663994499072"
# Pin the registry version used when testing facade projection.
KNOWN_VERSION = "1"
# Build the canonical endpoint resource used to check environment overrides.
RESOURCE = f"projects/{PROJECT}/locations/{REGION}/endpoints/{ENDPOINT}"
# Keep the verified schema in the untracked milestone runtime directory.
TARGET = Path("var/milestone4/420-verified-schema.json")
# Name the facade token checked against both vocabulary and trained columns.
FRONT = "facade_locations_front_facade"

# Use the Windows command launcher when running from Git Bash.
GCLOUD = shutil.which("gcloud.cmd") or shutil.which("gcloud")

if GCLOUD is None:
    raise FileNotFoundError("Google Cloud CLI executable was not found.")


# Run read-only gcloud metadata and storage commands in the selected project.
def read_cloud(*args):
    # Run the CLI without prompting and target the shared project explicitly.
    result = subprocess.run(
        [GCLOUD, *args, f"--project={PROJECT}", "--quiet"],
        # Capture output and limit the wait for a metadata operation.
        capture_output=True,
        text=True,
        timeout=50,
    )
    # Detect a failed cloud lookup before interpreting stdout as JSON.
    if result.returncode:
        # Surface the CLI diagnostic or name the failed command.
        raise ValueError(result.stderr.strip() or f"gcloud {args[0]} failed.")
    # Return the successful command's output to its caller.
    return result.stdout


# Verify the model can interpret this vocabulary before attaching its metadata to the local run.
# Validate the schema contract and report how it treats facade location.
def schema_status(content):
    # Decode the registered feature schema.
    schema = json.loads(content)
    # Require the tested object shape and schema version.
    if not isinstance(schema, dict) or schema.get("schema_version") != "1.0.0":
        # Reject an unverified schema version before enabling the adapter.
        raise ValueError("Schema version differs from the MS4 adapter's tested version 1.0.0.")
    # Check every schema list the classifier integration relies on.
    for key in ("categorical_features", "model_features", "work_tokens", "required_inputs"):
        # Require a populated list of strings for each declared schema field.
        if (
            not isinstance(schema.get(key), list)
            or not schema[key]
            or not all(isinstance(item, str) for item in schema[key])
        ):
            # Identify the specific field that failed validation.
            raise ValueError(f"Missing or invalid classifier schema field: {key}.")
    # Check the expected normalized token column name.
    if schema.get("work_token_column") != "feature_work_tokens":
        # Reject incompatible input-column conventions.
        raise ValueError("Unexpected model input column for work tokens.")
    # Read the accepted work-token vocabulary.
    vocabulary = schema["work_tokens"]
    # Read the columns actually learned by the classifier.
    features = schema["model_features"]
    # Test whether the facade token is accepted and trained.
    if FRONT in vocabulary and FRONT in features:
        # Describe a schema that can explicitly score the facade feature.
        status = "front-facade token is accepted and is a trained model feature"
    # Test for acceptance without a matching learned feature.
    elif FRONT in vocabulary:
        # Explain why token acceptance alone cannot establish a trained effect.
        status = "front-facade token is accepted, but it is absent from trained model features"
    # Detect a trained feature missing from its own input vocabulary.
    elif FRONT in features:
        # Report this inconsistent schema rather than silently projecting it.
        raise ValueError("Front-facade token appears in trained features but is missing from the input vocabulary.")
    # Handle a facade token absent from both sets.
    else:
        # Mark the documented limitation expected for the full proposal.
        status = "front-facade token is outside the model vocabulary; full-case limitation expected"
    # Return a human-readable schema summary with the trained feature count.
    return f"{len(features)} trained features; {status}."


# Identify the traffic-serving deployment and read the schema for its exact model version.
# Follow the live endpoint's traffic assignment back to the versioned registry artifact.
def registered_schema():
    # Use the same region and JSON output for endpoint and model inspection.
    flags = (f"--region={REGION}", "--format=json")
    # Read the deployed endpoint metadata without sending an inference request.
    ep = json.loads(read_cloud("ai", "endpoints", "describe", ENDPOINT, *flags))
    # Collect only deployments receiving nonzero traffic.
    selected = [key for key, share in ep.get("trafficSplit", {}).items() if share]
    # Require all traffic to still go to the one verified deployment.
    if selected != [KNOWN_DEPLOYMENT] or ep["trafficSplit"][KNOWN_DEPLOYMENT] != 100:
        # Stop before applying an old assumption to a changed traffic split.
        raise ValueError(
            "Endpoint traffic changed since the paired-case verification. Check the team's current deployment before using the previous schema."  # noqa: E501
        )
    # Locate the selected entry in the endpoint's deployed model metadata.
    item = next((m for m in ep.get("deployedModels", []) if str(m.get("id")) == KNOWN_DEPLOYMENT), {})
    # Extract the registry model ID from the resource name.
    model = item.get("model", "").rsplit("/", 1)[-1].split("@")[0]
    # Compare both model identity and exact registry version.
    if model != KNOWN_MODEL or str(item.get("modelVersionId")) != KNOWN_VERSION:
        # Reject a changed model/version before loading the earlier adapter schema.
        raise ValueError(
            "The served model version changed since the 420 experiment. Confirm the new deployment before testing with the old adapter."  # noqa: E501
        )
    # Read metadata for the exact registered model version.
    details = json.loads(read_cloud("ai", "models", "describe", f"{model}@{KNOWN_VERSION}", *flags))
    # Find its artifact location in Cloud Storage.
    uri = details.get("artifactUri", "")
    # Verify the registry version again and require a GCS artifact path.
    if str(details.get("versionId")) != KNOWN_VERSION or not uri.startswith("gs://"):
        # Reject missing or incompatible model artifact metadata.
        raise ValueError("Missing artifact URI or mismatched version on the registered model.")
    # Read the schema stored alongside the model artifacts.
    return read_cloud("storage", "cat", uri.rstrip("/") + "/feature_schema.json")


# Publish a complete schema file without exposing a partially written document.
def write_atomic(target, content):
    # Create the parent directory if this is the first local startup.
    target.parent.mkdir(parents=True, exist_ok=True)
    # Open a temporary sibling file so replacement stays on one filesystem.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as stage:
        # Write the full schema into the staging file.
        stage.write(content)
    # Attempt to publish the completed staging file.
    try:
        # Atomically replace the target path with the completed schema.
        os.replace(stage.name, target)
    # Clean up staging data even after a failed replacement.
    finally:
        # Remove any staging file still present.
        Path(stage.name).unlink(missing_ok=True)


# Choose the verified on-disk artifact or refresh it from the registered model.
# Use a validated cached schema or verify the currently served model before startup.
def main():
    # Build the small command-line interface from the module description.
    parser = argparse.ArgumentParser(description=__doc__)
    # Let the launcher explicitly recheck the active registry and artifact.
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Recheck deployment metadata and schema through gcloud; never runs a prediction.",
    )
    # Read the requested startup options.
    args = parser.parse_args()
    # Check that an environment override still identifies the known endpoint.
    if os.environ.get("ENDPOINT_NAME", RESOURCE) != RESOURCE:
        # Reject a mismatched endpoint before applying the verified adapter.
        raise ValueError(
            "ENDPOINT_NAME selects a different endpoint from the 420 experiment. Use a matching model schema."
        )
    # Prefer the existing verified file if no refresh was requested.
    if TARGET.is_file() and not args.refresh:
        # Explain that startup is using previously verified metadata.
        print("Using the on-disk schema previously verified for the 420 case.")
        # Validate and describe the local schema before continuing.
        print(schema_status(TARGET.read_text()))
        # Finish without querying the registry on a cache hit.
        return
    # Announce the metadata check so it can be distinguished from a prediction.
    print(
        "Reading the deployed model and schema from GCP. No prediction or generation request will be made.", flush=True
    )
    # Fetch the schema tied to the active deployment.
    content = registered_schema()
    # Validate the downloaded payload before writing or comparing it.
    status = schema_status(content)
    # Compare semantic JSON content with the prior on-disk copy when present.
    if TARGET.is_file() and json.loads(TARGET.read_text()) != json.loads(content):
        # Keep the existing file and flag conflicting versions for investigation.
        raise ValueError(
            "The GCS artifact differs from the previously verified local schema. The local file was preserved. Compare the files before repeating the study."  # noqa: E501
        )
    # Check whether this is the initial local schema capture.
    if not TARGET.is_file():
        # Persist the first verified copy atomically.
        write_atomic(TARGET, content)
    # Report the verified model version and the file read by the orchestrator.
    print(f"Vertex model {KNOWN_MODEL}@{KNOWN_VERSION}; verified schema at {TARGET}.")
    # Print the vocabulary conclusion for the facade case.
    print(status)


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Run the schema check under one command-line error handler.
    try:
        # Verify the active model or the cached schema.
        main()
    # Handle malformed metadata, unavailable files and cloud command timeouts.
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        # Return a concise diagnostic to the person starting the stack.
        sys.exit(str(error))
