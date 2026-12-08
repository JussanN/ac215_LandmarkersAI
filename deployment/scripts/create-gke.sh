#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
project=$gke_project
zone=$gke_zone
cluster=$gke_cluster
address=$gke_address
# The global address is owned by setup-gke-base.sh and must preexist.
gcloud compute addresses describe "$address" --global --project "$project" >/dev/null

# One zonal Standard cluster, two fixed nodes, existing default VPC/subnet and registry.
if ! gcloud container clusters describe "$cluster" --zone "$zone" --project "$project" >/dev/null 2>&1; then
  gcloud container clusters create "$cluster" \
    --project "$project" --zone "$zone" \
    --network default --subnetwork default \
    --enable-ip-alias --workload-pool "$project.svc.id.goog" \
    --gateway-api standard --release-channel regular \
    --machine-type e2-standard-2 --num-nodes 2 \
    --disk-type pd-standard --disk-size 50 \
    --scopes https://www.googleapis.com/auth/cloud-platform \
    --labels app=landmarkers
fi
gcloud container clusters get-credentials "$cluster" --zone "$zone" --project "$project"
kubectl wait --for=condition=Established crd/gateways.gateway.networking.k8s.io --timeout=300s
