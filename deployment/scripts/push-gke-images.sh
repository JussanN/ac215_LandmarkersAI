#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
# Bundle creation records the checkout SHA; fail before building or pushing if Git cannot read it.
git rev-parse --verify HEAD >/dev/null
uv run --project deployment --locked python deployment/scripts/check-release.py
source deployment/scripts/gke-target.sh
project=$gke_project
registry="$gke_region-docker.pkg.dev/$project/$gke_registry"
tag="stage4-$(date -u +%Y%m%dT%H%M%SZ)"
docker compose build research-desk orchestrator property_resolver rag_service
gcloud auth configure-docker "$gke_region-docker.pkg.dev" --quiet
services=(research-desk orchestrator property-resolver rag-service)
sources=(landmarkers-ms4-research-desk:latest landmarkers-ms4-orchestrator:latest landmarkers-ms4-property_resolver:latest landmarkers-ms4-rag_service:latest)
image_args=()
for i in "${!services[@]}"; do
  target="$registry/${services[$i]}:$tag"
  docker tag "${sources[$i]}" "$target"
  docker push "$target"
  digest=$(gcloud artifacts docker images describe "$target" --project "$project" --format='value(image_summary.digest)')
  [[ "$digest" == sha256:* ]] || { echo "No immutable digest for $target" >&2; exit 1; }
  image_args+=(--image "${services[$i]}=$registry/${services[$i]}@$digest")
done
uv run --project deployment --locked python deployment/scripts/release-bundle.py create "${image_args[@]}"
uv run --project deployment --locked python deployment/scripts/release-bundle.py render
raw=$(mktemp)
rendered=$(mktemp)
trap 'rm -f "$raw" "$rendered"' EXIT
kubectl kustomize deployment/k8s/gke-generated >"$raw"
uv run --project deployment --locked python deployment/scripts/render-locked.py "$raw" "$rendered"
uv run --project deployment --locked python deployment/scripts/check-gke-render.py "$rendered"
echo 'Pinned GKE images in deployment/k8s/gke-generated/kustomization.yaml'
