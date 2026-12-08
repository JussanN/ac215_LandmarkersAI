#!/usr/bin/env bash
# Normal app update. This entry point cannot create a cluster, namespace, Gateway, or HTTPRoute.
set -euo pipefail
[[ $# -eq 0 ]] || { echo "Usage: $0" >&2; exit 2; }
source "$(dirname "${BASH_SOURCE[0]}")/gke-release-common.sh"

prepare_gke_release
gke_app_rendered=$(mktemp)
uv run --project deployment --locked python deployment/scripts/select-gke-app.py "$gke_rendered" "$gke_app_rendered"
check_gke_base
check_gke_certificate
bash deployment/scripts/check-gke-dns.sh
connect_existing_gke_cluster
uv run --project deployment --locked python deployment/scripts/check-gke-live.py
apply_gke_schema
kubectl --context "$gke_context" -n "$gke_namespace" apply -f "$gke_app_rendered"
wait_gke_workloads
echo 'Updated existing GKE app workloads; public Gateway and HTTPRoute were not applied.'
