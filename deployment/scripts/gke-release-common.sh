#!/usr/bin/env bash
# Shared release preparation and workload helpers for normal updates and explicit reopen.
set -euo pipefail

gke_release_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$gke_release_root"
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"

prepare_gke_release() {
  uv run --project deployment --locked python deployment/scripts/check-release.py
  gke_bundle=${LANDMARKERS_RELEASE_BUNDLE:-var/kubernetes/release-bundle.json}
  uv run --project deployment --locked python deployment/scripts/release-bundle.py verify --bundle "$gke_bundle"
  uv run --project deployment --locked python deployment/scripts/release-bundle.py render --bundle "$gke_bundle"
  gke_raw=$(mktemp)
  gke_rendered=$(mktemp)
  trap 'rm -f "$gke_raw" "$gke_rendered" "${gke_app_rendered:-}"' EXIT
  kubectl kustomize deployment/k8s/gke-generated >"$gke_raw"
  uv run --project deployment --locked python deployment/scripts/render-locked.py "$gke_raw" "$gke_rendered"
  uv run --project deployment --locked python deployment/scripts/check-gke-render.py "$gke_rendered"
}

connect_existing_gke_cluster() {
  # get-credentials fails if the cluster is absent; this path never creates one.
  gcloud container clusters get-credentials "$gke_cluster" --zone "$gke_zone" --project "$gke_project"
  [[ $(kubectl config current-context) == "$gke_context" ]] || {
    echo 'Refusing deployment: unexpected kubectl context.' >&2
    exit 1
  }
}

check_gke_base() {
  local ip
  ip=$(gcloud compute addresses describe "$gke_address" --global --project "$gke_project" --format='value(address)')
  [[ -n "$ip" ]] || { echo "Reserved address $gke_address is missing an IP." >&2; exit 1; }
  gcloud certificate-manager maps describe "$gke_certificate_map" --location=global --project="$gke_project" >/dev/null
}

check_gke_certificate() {
  local state
  state=$(gcloud certificate-manager certificates describe "$gke_certificate" \
    --location=global --project="$gke_project" --format='value(managed.state)')
  [[ "$state" == ACTIVE ]] || {
    echo "HTTPS certificate is $state; deployment requires ACTIVE." >&2
    exit 1
  }
}

apply_gke_schema() {
  kubectl --context "$gke_context" -n "$gke_namespace" create configmap classifier-schema \
    --from-file=classifier-schema.json=deployment/releases/production/classifier-schema.json \
    --dry-run=client -o yaml | kubectl --context "$gke_context" -n "$gke_namespace" apply -f -
}

wait_gke_workloads() {
  local service
  for service in property-resolver rag-service orchestrator research-desk; do
    kubectl --context "$gke_context" -n "$gke_namespace" rollout status "deployment/$service" --timeout=900s
  done
}
