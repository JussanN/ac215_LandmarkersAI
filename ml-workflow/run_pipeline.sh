#!/usr/bin/env bash
set -euo pipefail

# Load local, non-secret overrides when present.
CONFIG_FILE="${CONFIG_FILE:-$(dirname "$0")/config.env}"
if [ -f "$CONFIG_FILE" ]; then
  # shellcheck disable=SC1090
  . "$CONFIG_FILE"
fi

# Phase 1 canonical configuration.
export GCP_PROJECT="${GCP_PROJECT:-apcomp-215-508000}"
export GCP_REGION="${GCP_REGION:-us-central1}"
export GCS_DATA_BUCKET="${GCS_DATA_BUCKET:-gs://ac215-landmarkersai-data}"
export GCS_PIPELINE_ROOT="${GCS_PIPELINE_ROOT:-gs://ac215-landmarkersai-data/pipeline-root/}"

# Required immutable artifact identities. These must be supplied in config.env
# or in the environment once a dataset/trainer/run has been selected.
: "${TRAINER_PACKAGE_URI:?Set TRAINER_PACKAGE_URI in ml-workflow/config.env}"
: "${DATASET_URI:?Set DATASET_URI in ml-workflow/config.env}"
: "${MODEL_OUTPUT_URI:?Set MODEL_OUTPUT_URI in ml-workflow/config.env}"
export TRAINER_VERSION="${TRAINER_VERSION:-git-$(git rev-parse HEAD)}"
export RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)-${TRAINER_VERSION#git-}}"

# Temporary compatibility aliases for reference-shaped commands.
export GCS_BUCKET_URI="${GCS_BUCKET_URI:-$GCS_DATA_BUCKET}"
export GCS_BUCKET_NAME="${GCS_BUCKET_NAME:-${GCS_DATA_BUCKET#gs://}}"
export GCS_PACKAGE_URI="${GCS_PACKAGE_URI:-${TRAINER_PACKAGE_URI%/*}}"

# Artifact Registry image used by all pipeline components.
export PIPELINE_IMAGE_URI=\
"${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/landmarkersai/ml-workflow:latest"

# Backward-compatible shell name; canonical name is GCS_PIPELINE_ROOT.
export PIPELINE_ROOT="$GCS_PIPELINE_ROOT"

# Preparation inputs and output prefix.
export RAW_OUTPUT_URI="${GCS_DATA_BUCKET}/datasets/raw/"
export PREPARED_OUTPUT_URI="${GCS_DATA_BUCKET}/datasets/prepared/"

echo "Running local modeling tests..."

uv run --project modeling --locked \
  python -m pytest -q modeling/tests

echo "Authenticating Docker..."

gcloud auth configure-docker \
  "${GCP_REGION}-docker.pkg.dev"

echo "Building pipeline image..."

docker build \
  -f ml-workflow/Dockerfile \
  -t "${PIPELINE_IMAGE_URI}" \
  .

echo "Pushing pipeline image..."

docker push "${PIPELINE_IMAGE_URI}"

echo "Compiling Vertex Pipeline..."

uv run --project modeling --locked \
  python ml-workflow/pipeline.py \
  compile \
  --output ml-workflow/pipeline.yaml

echo "Submitting Vertex Pipeline..."

uv run --project modeling --locked \
  python ml-workflow/pipeline.py \
  run \
  --output ml-workflow/pipeline.yaml \
  --project "${GCP_PROJECT}" \
  --region "${GCP_REGION}" \
  --pipeline-root "${GCS_PIPELINE_ROOT}" \
  --raw-output-uri "${RAW_OUTPUT_URI}" \
  --prepared-output-uri "${PREPARED_OUTPUT_URI}" \
  --dataset-uri "${DATASET_URI}" \
  --trainer-package-uri "${TRAINER_PACKAGE_URI}" \
  --trainer-version "${TRAINER_VERSION}" \
  --model-output-uri "${MODEL_OUTPUT_URI}" \
  --staging-bucket "${GCS_DATA_BUCKET}"

echo "Pipeline completed."
