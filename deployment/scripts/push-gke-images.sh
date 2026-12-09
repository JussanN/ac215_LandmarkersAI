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
services=(research-desk orchestrator property-resolver rag-service)
dockerfiles=(services/research_desk/Dockerfile services/orchestrator/Dockerfile services/property_resolver/Dockerfile services/rag_service/Dockerfile)
contexts=(services/research_desk . . .)
tags=()
for service in "${services[@]}"; do
  tags+=("$(python3 deployment/scripts/image_inputs.py "$service")")
done
gcloud auth configure-docker "$gke_region-docker.pkg.dev" --quiet
image_args=()
for i in "${!services[@]}"; do
  service=${services[$i]}
  tag=${tags[$i]}
  target="$registry/$service:$tag"
  digest=$(gcloud artifacts docker images describe "$target" --project "$project" --format='value(image_summary.digest)' 2>/dev/null) || digest=
  if [[ "$digest" != sha256:* ]]; then
    echo "Building changed image: $service ($tag)"
    docker build --platform linux/amd64 -f "${dockerfiles[$i]}" -t "$target" "${contexts[$i]}"
    docker push "$target"
    digest=$(gcloud artifacts docker images describe "$target" --project "$project" --format='value(image_summary.digest)')
  else
    echo "Reusing unchanged image: $service ($tag)"
  fi
  [[ "$digest" == sha256:* ]] || { echo "No immutable digest for $target" >&2; exit 1; }
  image_args+=(--image "$service=$registry/$service@$digest")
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
