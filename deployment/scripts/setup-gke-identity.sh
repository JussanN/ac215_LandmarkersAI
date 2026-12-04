#!/usr/bin/env bash
set -euo pipefail
project=apcomp-215-508000
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
principal() {
  printf 'principal://iam.googleapis.com/projects/%s/locations/global/workloadIdentityPools/%s.svc.id.goog/subject/ns/landmarkers/sa/%s' "$number" "$project" "$1"
}
for service in research-desk rag-service orchestrator; do
  gcloud projects add-iam-policy-binding "$project" --quiet \
    --member="$(principal "$service")" --role=roles/aiplatform.user >/dev/null
done
for service in rag-service orchestrator; do
  gcloud storage buckets add-iam-policy-binding gs://landmarkersai \
    --member="$(principal "$service")" --role=roles/storage.objectViewer >/dev/null
done
echo 'Workload Identity Federation bound for Desk, RAG, and orchestrator. Resolver has no cloud IAM binding.'
