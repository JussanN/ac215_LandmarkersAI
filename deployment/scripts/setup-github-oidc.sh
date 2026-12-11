#!/usr/bin/env bash
# One-time GitHub Actions identity bootstrap. Never run from app CD.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
source deployment/scripts/gke-target.sh

pool_id=landmarkers-github
provider_id=github-main
account_id=landmarkers-github-cd
account_email="$account_id@$gke_project.iam.gserviceaccount.com"
repository=JussanN/ac215_LandmarkersAI
owner=JussanN
project_number=$(gcloud projects describe "$gke_project" --format='value(projectNumber)')
pool_name="projects/$project_number/locations/global/workloadIdentityPools/$pool_id"
provider_name="$pool_name/providers/$provider_id"
legacy_condition="assertion.repository_owner=='$owner' && assertion.repository=='$repository' && assertion.ref=='refs/heads/main' && (assertion.workflow_ref=='$repository/.github/workflows/deployment-toolchain-oidc.yaml@refs/heads/main' || assertion.workflow_ref=='$repository/.github/workflows/deploy-app.yaml@refs/heads/main')"
condition="assertion.repository_owner=='$owner' && assertion.repository=='$repository' && assertion.ref=='refs/heads/main' && (assertion.workflow_ref=='$repository/.github/workflows/deployment-toolchain-oidc.yaml@refs/heads/main' || assertion.workflow_ref=='$repository/.github/workflows/deploy-app.yaml@refs/heads/main' || assertion.workflow_ref=='$repository/.github/workflows/ml-automation.yaml@refs/heads/main')"
mapping='google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref'

if ! gcloud iam workload-identity-pools describe "$pool_id" --project "$gke_project" --location global >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "$pool_id" --project "$gke_project" \
    --location global --display-name='Landmarkers GitHub Actions'
fi

if gcloud iam workload-identity-pools providers describe "$provider_id" --project "$gke_project" \
  --location global --workload-identity-pool "$pool_id" >/dev/null 2>&1; then
  actual_condition=$(gcloud iam workload-identity-pools providers describe "$provider_id" \
    --project "$gke_project" --location global --workload-identity-pool "$pool_id" \
    --format='value(attributeCondition)')
  if [[ "$actual_condition" == "$legacy_condition" ]]; then
    gcloud iam workload-identity-pools providers update-oidc "$provider_id" \
      --project "$gke_project" --location global --workload-identity-pool "$pool_id" \
      --attribute-condition="$condition" --quiet >/dev/null
  elif [[ "$actual_condition" != "$condition" ]]; then
    echo 'Existing GitHub OIDC provider has a different trust condition; inspect it before continuing.' >&2
    exit 1
  fi
else
  gcloud iam workload-identity-pools providers create-oidc "$provider_id" \
    --project "$gke_project" --location global --workload-identity-pool "$pool_id" \
    --display-name='Landmarkers GitHub main' \
    --issuer-uri='https://token.actions.githubusercontent.com' \
    --attribute-mapping="$mapping" --attribute-condition="$condition"
fi

if ! gcloud iam service-accounts describe "$account_email" --project "$gke_project" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$account_id" --project "$gke_project" \
    --display-name='Landmarkers GitHub app CD'
fi

gcloud iam service-accounts add-iam-policy-binding "$account_email" \
  --project "$gke_project" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/$pool_name/attribute.repository/$repository" \
  --condition=None --quiet >/dev/null

member="serviceAccount:$account_email"
gcloud artifacts repositories add-iam-policy-binding "$gke_registry" \
  --project "$gke_project" --location "$gke_region" \
  --member="$member" --role=roles/artifactregistry.writer \
  --condition=None --quiet >/dev/null
for role in roles/container.clusterViewer roles/compute.viewer roles/certificatemanager.viewer; do
  gcloud projects add-iam-policy-binding "$gke_project" --member="$member" \
    --role="$role" --condition=None --quiet >/dev/null
done

# GKE authenticates the impersonated Google service account as its email.
# Only the reviewed Role and namespace-read ClusterRole are bound to that user.
gcloud container clusters get-credentials "$gke_cluster" --project "$gke_project" --zone "$gke_zone" >/dev/null
[[ $(kubectl config current-context) == "$gke_context" ]] || {
  echo 'Refusing RBAC setup: unexpected Kubernetes context.' >&2
  exit 1
}
kubectl --context "$gke_context" get namespace "$gke_namespace" >/dev/null
kubectl --context "$gke_context" apply -f deployment/k8s/github-deploy-rbac.yaml

# Separate identity for gated training and Vertex model promotion. The app CD
# identity keeps its namespace-scoped Kubernetes permissions only.
ml_account_id=landmarkers-github-ml
ml_account_email="$ml_account_id@$gke_project.iam.gserviceaccount.com"
if ! gcloud iam service-accounts describe "$ml_account_email" --project "$gke_project" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$ml_account_id" --project "$gke_project" \
    --display-name='Landmarkers GitHub gated ML deployment'
fi
gcloud iam service-accounts add-iam-policy-binding "$ml_account_email" \
  --project "$gke_project" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/$pool_name/attribute.repository/$repository" \
  --condition=None --quiet >/dev/null
ml_member="serviceAccount:$ml_account_email"
gcloud artifacts repositories add-iam-policy-binding "$gke_registry" \
  --project "$gke_project" --location "$gke_region" \
  --member="$ml_member" --role=roles/artifactregistry.writer \
  --condition=None --quiet >/dev/null
gcloud storage buckets add-iam-policy-binding "gs://$gke_bucket" \
  --member="$ml_member" --role=roles/storage.objectAdmin --quiet >/dev/null
gcloud storage buckets add-iam-policy-binding "gs://$gke_bucket" \
  --member="$ml_member" --role=roles/storage.bucketViewer --quiet >/dev/null
gcloud projects add-iam-policy-binding "$gke_project" \
  --member="$ml_member" --role=roles/aiplatform.user --condition=None --quiet >/dev/null
gcloud iam service-accounts add-iam-policy-binding "ml-workflow@$gke_project.iam.gserviceaccount.com" \
  --project "$gke_project" --role=roles/iam.serviceAccountUser \
  --member="$ml_member" --condition=None --quiet >/dev/null

printf 'GCP_WORKLOAD_IDENTITY_PROVIDER=%s\n' "$provider_name"
printf 'GCP_DEPLOY_SERVICE_ACCOUNT=%s\n' "$account_email"
printf 'GCP_ML_AUTOMATION_SERVICE_ACCOUNT=%s\n' "$ml_account_email"
echo 'Set these as GitHub Actions repository variables, then run the OIDC smoke workflow on main.'
