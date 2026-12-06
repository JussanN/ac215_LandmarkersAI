#!/usr/bin/env bash
# Long-lived public address. Run once during base bootstrap, never from app CD.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
if ! gcloud compute addresses describe "$gke_address" --global --project "$gke_project" >/dev/null 2>&1; then
  gcloud compute addresses create "$gke_address" --global --ip-version IPV4 --project "$gke_project"
fi
gcloud compute addresses describe "$gke_address" --global --project "$gke_project" --format='value(address)'
