#!/usr/bin/env bash
# Explicit operator path to restore the public site in an existing cluster.
set -euo pipefail
if [[ $# -ne 2 || ${1:-} != --confirm-reopen ]]; then
  echo "Usage: $0 --confirm-reopen landmarkersai.com" >&2
  exit 2
fi
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
if [[ ${2:-} != "$gke_hostname" ]]; then
  echo "Usage: $0 --confirm-reopen $gke_hostname" >&2
  exit 2
fi
source "$(dirname "${BASH_SOURCE[0]}")/gke-release-common.sh"

uv run --project deployment --locked python deployment/scripts/check-release.py
check_gke_base
check_gke_certificate
connect_existing_gke_cluster
namespace_result=$(kubectl --context "$gke_context" get namespace "$gke_namespace" --ignore-not-found -o name)
if [[ -n "$namespace_result" ]]; then
  # Routine reopen: the namespace and workloads stayed running during closure.
  wait_gke_workloads
  public_rendered=$(mktemp)
  trap 'rm -f "$public_rendered"' EXIT
  uv run --project deployment --locked python deployment/scripts/render-locked.py \
    deployment/k8s/gke/gateway.yaml "$public_rendered" --public-only
  kubectl --context "$gke_context" -n "$gke_namespace" apply -f "$public_rendered"
else
  # Recover a namespace removed by an older undeploy script. Its saved digest
  # list can recreate the local release bundle without rebuilding images.
  if [[ ! -f "${LANDMARKERS_RELEASE_BUNDLE:-var/kubernetes/release-bundle.json}" ]]; then
    if [[ -n "${LANDMARKERS_RELEASE_BUNDLE:-}" ]]; then
      echo "Release bundle $LANDMARKERS_RELEASE_BUNDLE is missing." >&2
      exit 1
    fi
    digest_list=var/kubernetes/gke-image-digests.txt
    [[ -f "$digest_list" ]] || {
      echo "No saved release bundle or image digest list. Restore a release bundle or publish images before reopening." >&2
      exit 1
    }
    uv run --project deployment --locked python deployment/scripts/release-bundle.py create --digest-list "$digest_list"
  fi
  prepare_gke_release
  kubectl --context "$gke_context" apply -f deployment/k8s/base/namespace.yaml
  apply_gke_schema
  kubectl --context "$gke_context" apply -f "$gke_rendered"
  wait_gke_workloads
fi
kubectl --context "$gke_context" -n "$gke_namespace" wait --for=condition=Programmed gateway/landmarkers --timeout=900s
ip=$(gcloud compute addresses describe "$gke_address" --global --project "$gke_project" --format='value(address)')
for attempt in {1..60}; do
  status=$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' \
    --connect-timeout 5 --max-time 10 "https://$gke_hostname/" 2>/dev/null) || status=
  if [[ "$status" == 200 ]]; then
    echo "Public Desk: https://$gke_hostname/ (reserved IP $ip)"
    exit 0
  fi
  if [[ "$attempt" == 60 ]]; then
    echo "Gateway is programmed, but https://$gke_hostname/ did not return HTTP 200 after 10 minutes." >&2
    exit 1
  fi
  sleep 10
done
