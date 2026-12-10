#!/usr/bin/env bash
set -euo pipefail

# Load local configuration without requiring manual export commands.
CONFIG_FILE="${CONFIG_FILE:-$(dirname "$0")/config.env}"
if [ -f "$CONFIG_FILE" ]; then
  # shellcheck disable=SC1090
  . "$CONFIG_FILE"
fi

# Exports
export GCP_PROJECT="${GCP_PROJECT:?Set GCP_PROJECT in model-deploy/config.env}"
export GCP_REGION="${GCP_REGION:?Set GCP_REGION in model-deploy/config.env}"
export MODEL_ARTIFACT_URI="${MODEL_ARTIFACT_URI:?Set MODEL_ARTIFACT_URI in model-deploy/config.env}"

export ENDPOINT_DISPLAY_NAME="${ENDPOINT_DISPLAY_NAME:-landmarkers-ai-pathway-endpoint}"
export MODEL_DISPLAY_NAME="${MODEL_DISPLAY_NAME:-landmarkers-ai-pathway}"
export MACHINE_TYPE="${MACHINE_TYPE:-n1-standard-2}"

# Use a separate image name so deployment does not overwrite the pipeline image.
export SERVING_IMAGE_URI="${SERVING_IMAGE_URI:-${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/landmarkersai/pathway-serving:latest}"

DEPLOY_ARGS=(
  --project "${GCP_PROJECT}"
  --region "${GCP_REGION}"
  --model-artifact-uri "${MODEL_ARTIFACT_URI}"
  --serving-image-uri "${SERVING_IMAGE_URI}"
  --endpoint-display-name "${ENDPOINT_DISPLAY_NAME}"
  --model-display-name "${MODEL_DISPLAY_NAME}"
  --machine-type "${MACHINE_TYPE}"
)
if [ -n "${VERTEX_PREDICTION_SERVICE_ACCOUNT:-}" ]; then
  DEPLOY_ARGS+=(--service-account "${VERTEX_PREDICTION_SERVICE_ACCOUNT}")
fi
if [ -n "${EXISTING_ENDPOINT:-}" ]; then
  : "${GATE_RESULT:?Set GATE_RESULT to the passing run's gate_result.json}"
  : "${CANDIDATE_SCHEMA:?Set CANDIDATE_SCHEMA to the run's feature_schema.json}"
  DEPLOY_ARGS+=(
    --existing-endpoint "${EXISTING_ENDPOINT}"
    --gate-result "${GATE_RESULT}"
    --candidate-schema "${CANDIDATE_SCHEMA}"
    --production-schema "deployment/releases/production/classifier-schema.json"
  )
  if [ -n "${DEPLOYMENT_RECORD:-}" ]; then
    DEPLOY_ARGS+=(--deployment-record "${DEPLOYMENT_RECORD}")
  fi
  if [ -n "${TRAFFIC_PERCENTAGE:-}" ]; then
    DEPLOY_ARGS+=(--traffic-percentage "${TRAFFIC_PERCENTAGE}")
  fi
  uv run --project modeling --locked python model-deploy/deploy_model.py "${DEPLOY_ARGS[@]}" --validate-only
fi

echo "Project: ${GCP_PROJECT}"
echo "Region: ${GCP_REGION}"
echo "Model artifacts: ${MODEL_ARTIFACT_URI}"
echo "Serving image: ${SERVING_IMAGE_URI}"

echo "Checking the model artifact prefix..."
gcloud storage ls "${MODEL_ARTIFACT_URI}"

echo "Authenticating Docker..."
gcloud auth configure-docker "${GCP_REGION}-docker.pkg.dev"

echo "Building serving image..."
docker build \
  -f model-deploy/Dockerfile \
  -t "${SERVING_IMAGE_URI}" \
  .

echo "Pushing serving image..."
docker push "${SERVING_IMAGE_URI}"

echo "Registering and deploying the model..."
uv run --project modeling --locked \
  python model-deploy/deploy_model.py "${DEPLOY_ARGS[@]}"

echo "Model deployment completed."
