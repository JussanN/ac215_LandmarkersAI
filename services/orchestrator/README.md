Deployment Guide: LandmarkersAI Microservices

This guide outlines the steps to containerize, push to Google Artifact Registry, and deploy the full landmarkersai stack to Cloud Run in project apcomp-215-508000 (us-central1).

Prerequisites

Ensure your terminal is authenticated with Google Cloud.

Set your active project context:

gcloud config set project apcomp-215-508000


Ensure you are in the root directory of your repository where the services/ folder is located.

Step 1: Build and Push Docker Images

Build each microservice container image locally and push them to your centralized Artifact Registry repository.

1. Property Resolver Service

docker build -f services/property_resolver/Dockerfile -t us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/property-resolver-service:latest .
docker push us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/property-resolver-service:latest


2. RAG Service

docker build -f services/rag_service/Dockerfile -t us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service:latest .
docker push us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service:latest


3. Orchestrator Gateway Service

docker build -f services/orchestrator/Dockerfile -t us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/orchestrator-revised-rag:latest .
docker push us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/orchestrator-revised-rag:latest


Step 2: Deploy Services to Cloud Run

Deploy the services in order, making sure internal services use internal-only ingress and the orchestrator exposes a public endpoint.

1. Deploy Property Resolver

gcloud run deploy property-resolver-service \
  --image=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/property-resolver-service:latest \
  --platform=managed \
  --region=us-central1 \
  --no-allow-unauthenticated \
  --ingress=internal-and-cloud-load-balancing \
  --service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com


2. Deploy RAG Service

gcloud run deploy rag-service \
  --image=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service:latest \
  --platform=managed \
  --region=us-central1 \
  --no-allow-unauthenticated \
  --ingress=internal-and-cloud-load-balancing \
  --service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com \
  --set-env-vars GCS_MODEL_BUCKET=landmarkersai,GCP_PROJECT=apcomp-215-508000,GCP_LOCATION=us-central1


3. Deploy Orchestrator Service

(Make sure to update the internal service URLs below with your exact Cloud Run URLs if they differ)

gcloud run deploy orchestrator-service \
  --image=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/orchestrator-revised-rag:latest \
  --platform=managed \
  --region=us-central1 \
  --allow-unauthenticated \
  --ingress=all \
  --service-account=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com \
  --set-env-vars PROPERTY_RESOLVER_URL=https://property-resolver-service-[HASH].us-central1.run.app/resolve,RAG_SERVICE_URL=https://rag-service-[HASH].us-central1.run.app/generate
