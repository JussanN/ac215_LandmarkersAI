#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPOSITORY_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPOSITORY_ROOT"

# Load local, non-secret overrides when present.
CONFIG_FILE="${CONFIG_FILE:-$SCRIPT_DIR/config.env}"
if [ -f "$CONFIG_FILE" ]; then
  # shellcheck disable=SC1090
  . "$CONFIG_FILE"
fi

# Phase 1 canonical configuration.
export GCP_PROJECT="${GCP_PROJECT:-apcomp-215-508000}"
export GCP_REGION="${GCP_REGION:-us-central1}"
export GCS_DATA_BUCKET="gs://landmarkersai"
export GCS_PIPELINE_ROOT="gs://landmarkersai/pipeline-root/"

export TRAINER_VERSION="${TRAINER_VERSION:-current}"
export RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
# Fixed artifact locations for this first pipeline iteration. Do not inherit
# stale artifact URI overrides from another workflow.
export TRAINER_PACKAGE_URI="${GCS_DATA_BUCKET}/models/trainer/trainer.tar.gz"
export DATASET_URI="${GCS_DATA_BUCKET}/datasets/model-training/"
export MODEL_OUTPUT_URI="${GCS_DATA_BUCKET}/models/"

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

echo "Publishing trainer archive..."

TRAINER_PACKAGE_URI="${TRAINER_PACKAGE_URI}" \
  sh modeling/package-trainer.sh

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
  --output ml-workflow/pipeline.yaml \
  --output-dir ml-workflow

echo "Submitting Vertex Pipeline..."

if ! grep -q "Name: landmarkers-ai-full-pipeline" ml-workflow/pipeline.yaml; then
  echo "Refusing to submit a non-LandmarkersAI pipeline template." >&2
  exit 1
fi
if grep -qi "cheese" ml-workflow/pipeline.yaml; then
  echo "Refusing to submit a cheese-app pipeline template." >&2
  exit 1
fi

echo "Pipeline template: ml-workflow/pipeline.yaml"
echo "Trainer package: ${TRAINER_PACKAGE_URI}"
echo "Dataset URI: ${DATASET_URI}"
echo "Model output URI: ${MODEL_OUTPUT_URI}"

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
