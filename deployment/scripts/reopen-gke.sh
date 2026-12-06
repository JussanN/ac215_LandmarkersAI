#!/usr/bin/env bash
# Explicit operator path to restore the public site in an existing cluster.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
if [[ $# -ne 2 || ${1:-} != --confirm-reopen || ${2:-} != "$gke_hostname" ]]; then
  echo "Usage: $0 --confirm-reopen $gke_hostname" >&2
  exit 2
fi
source "$(dirname "${BASH_SOURCE[0]}")/gke-release-common.sh"

prepare_gke_release
check_gke_base
check_gke_certificate
connect_existing_gke_cluster
kubectl --context "$gke_context" apply -f deployment/k8s/base/namespace.yaml
apply_gke_schema
kubectl --context "$gke_context" apply -f "$gke_rendered"
wait_gke_workloads
kubectl --context "$gke_context" -n "$gke_namespace" wait --for=condition=Programmed gateway/landmarkers --timeout=900s
ip=$(gcloud compute addresses describe "$gke_address" --global --project "$gke_project" --format='value(address)')
echo "Public Desk: https://$gke_hostname/ (reserved IP $ip)"
