#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
uv run --project deployment --locked python deployment/scripts/check-release.py
project=apcomp-215-508000
registry="us-central1-docker.pkg.dev/$project/landmarkersai"
tag="stage4-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p var/kubernetes
: >var/kubernetes/gke-image-digests.txt
docker compose build research-desk orchestrator property_resolver rag_service
gcloud auth configure-docker us-central1-docker.pkg.dev --quiet
services=(research-desk orchestrator property-resolver rag-service)
sources=(landmarkers-ms4-research-desk:latest landmarkers-ms4-orchestrator:latest landmarkers-ms4-property_resolver:latest landmarkers-ms4-rag_service:latest)
digests=()
for i in "${!services[@]}"; do
  target="$registry/${services[$i]}:$tag"
  docker tag "${sources[$i]}" "$target"
  docker push "$target"
  digest=$(gcloud artifacts docker images describe "$target" --project "$project" --format='value(image_summary.digest)')
  [[ "$digest" == sha256:* ]] || { echo "No immutable digest for $target" >&2; exit 1; }
  digests[$i]=$digest
done
generated=deployment/k8s/gke-generated
mkdir -p "$generated"
cat > "$generated/kustomization.yaml" <<YAML
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../gke
images:
YAML
for i in "${!services[@]}"; do
  cat >> "$generated/kustomization.yaml" <<YAML
  - name: landmarkers/${services[$i]}
    newName: $registry/${services[$i]}
    digest: ${digests[$i]}
YAML
  echo "${services[$i]} $registry/${services[$i]}@${digests[$i]}" >>var/kubernetes/gke-image-digests.txt
done
kubectl kustomize "$generated" >/private/tmp/landmarkers-gke-rendered.yaml
echo "Pinned GKE images in $generated/kustomization.yaml"
