#!/usr/bin/env bash
# Run once as a project, bucket, cluster and GitHub repo administrator.
set -euo pipefail
: "${GCP_PROJECT:?Set the billing-enabled GCP project}"
: "${GITHUB_REPOSITORY:?Set the GitHub owner/repository for the team}"
GCP_REGION=${GCP_REGION:-us-central1}
GKE_LOCATION=${GKE_LOCATION:-$GCP_REGION}
GKE_CLUSTER=${GKE_CLUSTER:-landmarkers-ms5}
GAR_REPOSITORY=${GAR_REPOSITORY:-landmarkers-ms5}
PREPARED_DATA_URI=${PREPARED_DATA_URI:-gs://landmarkersai/datasets/prepared}
MODEL_RELEASE_ROOT=${MODEL_RELEASE_ROOT:-gs://landmarkersai/ms5/releases}
RAG_BUCKET=${RAG_BUCKET:-landmarkersai}
namespace=landmarkers-ms5
pool=ms5-github
provider=ms5-main
runtime="ms5-runtime@${GCP_PROJECT}.iam.gserviceaccount.com"
deploy="ms5-deploy@${GCP_PROJECT}.iam.gserviceaccount.com"
nodes="ms5-nodes@${GCP_PROJECT}.iam.gserviceaccount.com"
for cmd in gcloud gh python3 kubectl gke-gcloud-auth-plugin; do command -v "$cmd" > /dev/null; done
[[ "$PREPARED_DATA_URI" =~ ^gs://([^/]+)/(.+)$ ]] || { echo "Set the prepared GCS path" >&2; exit 1; }
data_bucket=${BASH_REMATCH[1]}
[[ "$MODEL_RELEASE_ROOT" =~ ^gs://([^/]+)/([a-zA-Z0-9._/-]+)$ ]] || { echo "Set the model release GCS path" >&2; exit 1; }
model_bucket=${BASH_REMATCH[1]}
model_prefix=${BASH_REMATCH[2]%/}
# Use numeric repository and owner IDs so a recycled name cannot gain access.
repo_id=$(gh api "repos/$GITHUB_REPOSITORY" --jq .id)
owner_id=$(gh api "repos/$GITHUB_REPOSITORY" --jq .owner.id)
[[ "$repo_id" =~ ^[0-9]+$ && "$owner_id" =~ ^[0-9]+$ ]]
branch=$(gh api "repos/$GITHUB_REPOSITORY" --jq .default_branch)
[[ "$branch" == "main" ]] || { echo "Choose the course repository with default branch main (found $branch)." >&2; exit 1; }
gcloud services enable container.googleapis.com compute.googleapis.com artifactregistry.googleapis.com \
    iam.googleapis.com sts.googleapis.com iamcredentials.googleapis.com aiplatform.googleapis.com \
    storage.googleapis.com cloudresourcemanager.googleapis.com --project="$GCP_PROJECT"

for account in ms5-nodes ms5-runtime ms5-deploy; do
    email="${account}@${GCP_PROJECT}.iam.gserviceaccount.com"
    if ! gcloud iam service-accounts describe "$email" --project="$GCP_PROJECT" >/dev/null 2>&1; then
        gcloud iam service-accounts create "$account" --project="$GCP_PROJECT"
    fi
done
project_role() {
    gcloud projects add-iam-policy-binding "$GCP_PROJECT" --role="$2" \
        --member="serviceAccount:$1" --condition=None > /dev/null
}
project_role "$nodes" roles/container.defaultNodeServiceAccount
project_role "$deploy" roles/container.clusterViewer
project_role "$runtime" roles/aiplatform.user
project_role "$runtime" roles/serviceusage.serviceUsageConsumer

if ! gcloud artifacts repositories describe "$GAR_REPOSITORY" --project="$GCP_PROJECT" \
    --location="$GCP_REGION" >/dev/null 2>&1; then
    gcloud artifacts repositories create "$GAR_REPOSITORY" --repository-format=docker \
        --immutable-tags --location="$GCP_REGION" --project="$GCP_PROJECT"
fi
for pair in "$nodes:reader" "$deploy:writer"; do
    gcloud artifacts repositories add-iam-policy-binding "$GAR_REPOSITORY" \
        --project="$GCP_PROJECT" --location="$GCP_REGION" --role="roles/artifactregistry.${pair##*:}" \
        --member="serviceAccount:${pair%:*}" >/dev/null
done

# Dataset and model readers need object listing for released model bundles.
for bucket in $(printf '%s\n' "$data_bucket" "$model_bucket" | sort -u); do
    gcloud storage buckets add-iam-policy-binding "gs://$bucket" \
        --member="serviceAccount:$deploy" --role=roles/storage.objectViewer --condition=None > /dev/null
done
for bucket in $(printf '%s\n' "$data_bucket" "$model_bucket" "$RAG_BUCKET" | sort -u); do
    gcloud storage buckets add-iam-policy-binding "gs://$bucket" \
        --member="serviceAccount:$runtime" --role=roles/storage.objectViewer --condition=None > /dev/null
done
# Limit artifact publishing to new objects below this MS5 prefix.
gcloud storage buckets add-iam-policy-binding "gs://$model_bucket" \
    --member="serviceAccount:$deploy" --role=roles/storage.objectCreator \
    --condition="title=ms5-model-publication,expression=resource.name.startsWith('projects/_/buckets/$model_bucket/objects/$model_prefix/')" > /dev/null

if ! gcloud container clusters describe "$GKE_CLUSTER" --region="$GKE_LOCATION" \
    --project="$GCP_PROJECT" >/dev/null 2>&1; then
    gcloud container clusters create-auto "$GKE_CLUSTER" --project="$GCP_PROJECT" \
        --region="$GKE_LOCATION" --service-account="$nodes" --enable-dns-access --release-channel=regular
fi
gcloud container clusters get-credentials "$GKE_CLUSTER" --region="$GKE_LOCATION" \
    --project="$GCP_PROJECT" --dns-endpoint
kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$namespace" create serviceaccount ms5-runtime --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$namespace" annotate serviceaccount ms5-runtime "iam.gke.io/gcp-service-account=$runtime" --overwrite
gcloud iam service-accounts add-iam-policy-binding "$runtime" --project="$GCP_PROJECT" \
    --role=roles/iam.workloadIdentityUser \
    --member="serviceAccount:${GCP_PROJECT}.svc.id.goog[$namespace/ms5-runtime]" >/dev/null
# GKE can identify an impersonated IAM account by email or numeric ID depending on token scopes.
deploy_id=$(gcloud iam service-accounts describe "$deploy" --project="$GCP_PROJECT" --format='value(uniqueId)')
[[ "$deploy_id" =~ ^[0-9]+$ ]]
kubectl -n "$namespace" apply -f - <<YAML
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: ms5-releaser
rules:
- apiGroups: ["apps"]
  resources: ["deployments", "deployments/scale"]
  verbs: ["create", "get", "list", "watch", "update", "patch"]
- apiGroups: ["apps"]
  resources: ["replicasets"]
  verbs: ["get", "list", "watch"]
- apiGroups: [""]
  resources: ["services"]
  verbs: ["create", "get", "list", "watch", "update", "patch"]
- apiGroups: [""]
  resources: ["pods", "events", "pods/log"]
  verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: ms5-releaser
subjects:
- kind: User
  name: "$deploy"
  apiGroup: rbac.authorization.k8s.io
- kind: User
  name: "$deploy_id"
  apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: Role
  name: ms5-releaser
  apiGroup: rbac.authorization.k8s.io
YAML

if ! gcloud iam workload-identity-pools describe "$pool" --location=global \
    --project="$GCP_PROJECT" >/dev/null 2>&1; then
    gcloud iam workload-identity-pools create "$pool" --location=global --project="$GCP_PROJECT"
fi
condition="assertion.repository_owner_id=='$owner_id' && assertion.repository_id=='$repo_id' && assertion.ref=='refs/heads/main' && assertion.event_name!='pull_request_target'"
provider_args=(--location=global --workload-identity-pool="$pool" --project="$GCP_PROJECT")
if ! gcloud iam workload-identity-pools providers describe "$provider" "${provider_args[@]}" >/dev/null 2>&1; then
    gcloud iam workload-identity-pools providers create-oidc "$provider" "${provider_args[@]}" \
        --issuer-uri=https://token.actions.githubusercontent.com \
        --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id" \
        --attribute-condition="$condition"
else
    current=$(gcloud iam workload-identity-pools providers describe "$provider" "${provider_args[@]}" --format='value(attributeCondition)')
    [[ "$current" == "$condition" ]] || { echo "The existing provider has different trust rules. Check pool ownership." >&2; exit 1; }
fi
provider_name=$(gcloud iam workload-identity-pools providers describe "$provider" "${provider_args[@]}" --format='value(name)')
pool_path=${provider_name%/providers/*}
gcloud iam service-accounts add-iam-policy-binding "$deploy" --project="$GCP_PROJECT" \
    --role=roles/iam.workloadIdentityUser \
    --member="principalSet://iam.googleapis.com/$pool_path/attribute.repository_id/$repo_id" >/dev/null

GCP_DEPLOY_SA=$deploy
GCP_WIF_PROVIDER=$provider_name
for variable in GCP_PROJECT GCP_REGION GKE_LOCATION GKE_CLUSTER GAR_REPOSITORY GCP_DEPLOY_SA \
    GCP_WIF_PROVIDER PREPARED_DATA_URI MODEL_RELEASE_ROOT; do
    gh variable set "$variable" --repo "$GITHUB_REPOSITORY" --body="${!variable}"
done
echo "MS5 namespace and GitHub variables configured for $GITHUB_REPOSITORY, project $GCP_PROJECT."
