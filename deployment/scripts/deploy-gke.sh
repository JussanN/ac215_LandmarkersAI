#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
project=apcomp-215-508000
zone=us-central1-a
cluster=landmarkers
context="gke_${project}_${zone}_${cluster}"
namespace=landmarkers
python3 deployment/scripts/check-release.py
[[ -f deployment/k8s/gke-generated/kustomization.yaml ]] || { echo 'Run push-gke-images.sh first.' >&2; exit 1; }
gcloud container clusters get-credentials "$cluster" --zone "$zone" --project "$project"
kubectl config current-context | grep -Fx "$context"
kubectl --context "$context" apply -f deployment/k8s/base/namespace.yaml
kubectl --context "$context" -n "$namespace" create configmap classifier-schema \
  --from-file=classifier-schema.json=var/milestone4/420-verified-schema.json \
  --dry-run=client -o yaml | kubectl --context "$context" -n "$namespace" apply -f -
kubectl --context "$context" kustomize deployment/k8s/gke-generated >/private/tmp/landmarkers-gke-rendered.yaml
python3 deployment/scripts/check-gke-render.py /private/tmp/landmarkers-gke-rendered.yaml
kubectl --context "$context" apply -f /private/tmp/landmarkers-gke-rendered.yaml
for service in property-resolver rag-service orchestrator research-desk; do
  kubectl --context "$context" -n "$namespace" rollout status "deployment/$service" --timeout=900s
done
kubectl --context "$context" -n "$namespace" wait --for=condition=Programmed gateway/landmarkers --timeout=900s
ip=$(gcloud compute addresses describe landmarkers-gke-ip --global --project "$project" --format='value(address)')
echo "Public Desk: http://$ip/"
