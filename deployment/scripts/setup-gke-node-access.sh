#!/usr/bin/env bash
# Identity bootstrap for GKE node image pulls; separate from cluster and app CD.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
number=$(gcloud projects describe "$gke_project" --format='value(projectNumber)')
gcloud artifacts repositories add-iam-policy-binding "$gke_registry" \
  --location "$gke_region" --project "$gke_project" \
  --member="serviceAccount:${number}-compute@developer.gserviceaccount.com" \
  --role=roles/artifactregistry.reader >/dev/null
