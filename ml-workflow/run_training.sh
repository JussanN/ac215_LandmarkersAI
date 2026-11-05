#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPOSITORY_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPOSITORY_ROOT"

export GCP_PROJECT="apcomp-215-508000"
export GCP_REGION="us-central1"
export GCS_DATA_BUCKET="gs://landmarkersai"
export GCS_PIPELINE_ROOT="gs://landmarkersai/pipeline-root/"
export TRAINER_PACKAGE_URI="gs://landmarkersai/models/trainer/trainer.tar.gz"
export DATASET_URI="gs://landmarkersai/datasets/model-training/"
export MODEL_OUTPUT_URI="gs://landmarkersai/models/"
export PIPELINE_IMAGE_URI="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/landmarkersai/ml-workflow:latest"

echo "Publishing trainer archive..."
TRAINER_PACKAGE_URI="$TRAINER_PACKAGE_URI" sh modeling/package-trainer.sh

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

echo "Compiling pipeline templates..."
uv run --project modeling --locked \
  python ml-workflow/pipeline.py compile \
  --output ml-workflow/pipeline.yaml \
  --output-dir ml-workflow

echo "Submitting training stage..."
uv run --project modeling --locked \
  python ml-workflow/pipeline.py run-stage \
  --stage training \
  --project "$GCP_PROJECT" \
  --region "$GCP_REGION" \
  --pipeline-root "$GCS_PIPELINE_ROOT" \
  --dataset-uri "$DATASET_URI" \
  --trainer-package-uri "$TRAINER_PACKAGE_URI" \
  --trainer-version current \
  --model-output-uri "$MODEL_OUTPUT_URI" \
  --staging-bucket "$GCS_DATA_BUCKET"
