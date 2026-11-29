# LandmarkersAI Microservices Deployment

This guide describes how to build, push, and deploy the LandmarkersAI microservices to Google Cloud Run using Google Artifact Registry.

The deployment targets GCP project `apcomp-215-508000` in region `us-central1`.

Run all commands in this guide from the repository root.

## Prerequisites

Before deploying, ensure that:

- Docker is installed and running.
- The Google Cloud CLI (`gcloud`) is installed.
- You are authenticated with Google Cloud.
- You have access to the project's Artifact Registry and Cloud Run resources.
- The `services/` directory exists in your repository root.

Set your active GCP project:

```bash
gcloud config set project apcomp-215-508000
```

Configure Docker to authenticate with Artifact Registry:

```bash
gcloud auth configure-docker us-central1-docker.pkg.dev
```

## 1. Build and push Docker images

Build each microservice image locally and push it to the centralized Artifact Registry repository.

The images are stored under:

```text
us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/
```

### Property Resolver Service

```bash
docker build -f services/property_resolver/Dockerfile \
  -t us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/property-resolver-service-ms3:latest .

docker push us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/property-resolver-service-ms3:latest
```

### RAG Service

```bash
docker build -f services/rag_service/Dockerfile \
  -t us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service-ms3:latest .

docker push us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service-ms3:latest
```

### Orchestrator Gateway Service

Make sure to point deployed endpoints to url endpoints in app.py
```bash
docker build -f services/orchestrator/Dockerfile \
  -t us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/orchestrator-ms3:latest .

docker push us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/orchestrator-ms3:latest
```

## 2. Deploy services to Cloud Run

Deploy the microservices in the following order:

1. Property Resolver
2. RAG Service
3. Orchestrator Gateway

The Property Resolver and RAG services are configured as internal services. The Orchestrator exposes a public endpoint and acts as the entry point for external requests.

All three services use the following service account:

```text
orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com
```
NOTE: actual deployed and used endpoint names may differ

### 2.1 Deploy Property Resolver

```bash
gcloud run deploy property-resolver-service-ms3 \
  --image=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/property-resolver-service-ms3:latest \
  --platform=managed \
  --region=us-central1 \
  --no-allow-unauthenticated \
  --ingress=all \
  --service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com \
  --set-env-vars=GCS_MODEL_BUCKET=landmarkersai,\
GCP_LOCATION=global
```

### 2.2 Deploy RAG Service

```bash
gcloud run deploy rag-service-ms3 \
  --image=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service-ms3:latest \
  --platform=managed \
  --region=us-central1 \
  --no-allow-unauthenticated \
  --ingress=all \
  --memory=2Gi \
  --service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com \
  --command="/bin/bash" \
  --args="/app/rag_service/start-cloud-run.sh" \
  --set-env-vars=GCS_MODEL_BUCKET=landmarkersai,\
GCP_PROJECT=apcomp-215-508000,\
GCP_LOCATION=global,\
RAG_MANIFEST_URI=gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json,\
RAG_MANIFEST_GENERATION=1794127841762576,\
CHROMA_REQUIRE_HTTP=0
```

### 2.3 Deploy Orchestrator Gateway

The Orchestrator connects the Property Resolver and RAG services and exposes the main API endpoint.

Replace the URL placeholders with the actual Cloud Run URLs retrieved from the previous deployment steps.

```bash
gcloud run deploy orchestrator-ms3 \
  --image=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/orchestrator-ms3:latest \
  --platform=managed \
  --region=us-central1 \
  --allow-unauthenticated \
  --ingress=all \
  --service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com \
  --set-env-vars=GCS_MODEL_BUCKET=landmarkersai,\
GCP_PROJECT=apcomp-215-508000,\
GCS_DATASET_PREFIX=datasets/prepared/
```

The Orchestrator is the public entry point. Internal services handle property resolution and retrieval-augmented generation.

### 3. Test Orchestrator
To test the endpoint and receive a response:

```bash
curl -X POST "https://orchestrator-ms3-507335899324.us-central1.run.app/analyze"   -H "Authorization: Bearer $(gcloud auth print-identity-token --impersonate-service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com)"   -H "Content-Type: application/json"   -d '{
    "address": "17 King Street, New York, NY 10014",
    "proposed_work": "Replace existing wood windows with double-hung aluminum windows",
    "operating_mode": "standard"
  }'
```
