#!/usr/bin/env bash
set -euo pipefail
project=apcomp-215-508000
zone=us-central1-a
cluster=landmarkers
address=landmarkers-gke-ip
number=$(gcloud projects describe "$project" --format='value(projectNumber)')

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
if ! gcloud compute addresses describe "$address" --global --project "$project" >/dev/null 2>&1; then
  gcloud compute addresses create "$address" --global --ip-version IPV4 --project "$project"
fi
# Nodes pull immutable images; workload access to Google APIs remains scoped to the pod identities.
gcloud artifacts repositories add-iam-policy-binding landmarkersai \
  --location us-central1 --project "$project" \
  --member="serviceAccount:${number}-compute@developer.gserviceaccount.com" \
  --role=roles/artifactregistry.reader >/dev/null
gcloud container clusters get-credentials "$cluster" --zone "$zone" --project "$project"
kubectl wait --for=condition=Established crd/gateways.gateway.networking.k8s.io --timeout=300s
