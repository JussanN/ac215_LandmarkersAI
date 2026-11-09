#!/usr/bin/env bash
set -euo pipefail

# Required GCP project.
export GCP_PROJECT="${GCP_PROJECT:?Set GCP_PROJECT first}"

# Default GCP region.
export GCP_REGION="${GCP_REGION:-us-central1}"

# Artifact Registry image used by all pipeline components.
export PIPELINE_IMAGE_URI=\
"${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/landmarkersai/ml-workflow:latest"

# Vertex pipeline artifact location.
export PIPELINE_ROOT="${PIPELINE_ROOT:-gs://ac215-2542-jussa-pipeline/pipeline-root}"

# This is the input required by prepare_datasets.py.
export PREPARED_PERMITS_URI=\
"gs://ac215-landmarkersai-data-test/datasets/prepared/lpc_permits.csv"

export PREPARED_BUILDINGS_URI=\
"gs://ac215-landmarkersai-data-test/datasets/prepared/lpc_buildings.csv"

echo "Running local modeling tests..."

uv run --project modeling --locked \
  python -m pytest -q modeling/tests

echo "Authenticating Docker..."

gcloud auth configure-docker \
  "${GCP_REGION}-docker.pkg.dev"

echo "Building pipeline image..."

docker build \
  -f ml_workflow/Dockerfile \
  -t "${PIPELINE_IMAGE_URI}" \
  .

echo "Pushing pipeline image..."

docker push "${PIPELINE_IMAGE_URI}"

echo "Compiling Vertex Pipeline..."

uv run --project modeling --locked \
  python -m ml_workflow.pipeline \
  compile \
  --output ml_workflow/pipeline.yaml

echo "Submitting Vertex Pipeline..."

uv run --project modeling --locked \
  python -m ml_workflow.pipeline \
  run \
  --output ml_workflow/pipeline.yaml \
  --project "${GCP_PROJECT}" \
  --region "${GCP_REGION}" \
  --pipeline-root "${PIPELINE_ROOT}" \
  --prepared-permits-uri "${PREPARED_PERMITS_URI}" \
  --prepared-buildings-uri "${PREPARED_BUILDINGS_URI}"

echo "Pipeline completed."