import os
import sys
import json
from pathlib import Path
from typing import Any
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import google.auth
import google.auth.transport.requests
from google.cloud import storage
from google.cloud import aiplatform

from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor

app = FastAPI(title="LandmarkersAI Orchestrator", version="0.1.0")

PROPERTY_RESOLVER_URL = os.environ.get(
    "PROPERTY_RESOLVER_URL", 
    "https://property-resolver-service-1052649853824.us-central1.run.app/resolve"
)
RAG_SERVICE_URL = os.environ.get(
    "RAG_SERVICE_URL", 
    "https://rag-service-1052649853824.us-central1.run.app/generate"
)

# Use /tmp for serverless write permissions
MODEL_BUNDLE_PATH = Path(os.environ.get("MODEL_BUNDLE_PATH", "/tmp/artifacts/models/lpc_pathway/prototype-2025-v1"))
GCS_MODEL_BUCKET = os.environ.get("GCS_MODEL_BUCKET", "landmarkersai")
GCS_MODEL_BLOB_PREFIX = os.environ.get("GCS_MODEL_BLOB_PREFIX", "models/model/")

DATASET_BUNDLE_PATH = Path(os.environ.get("DATASET_BUNDLE_PATH", "/tmp/data/datasets/prepared"))
GCS_DATASET_PREFIX = os.environ.get("GCS_DATASET_PREFIX", "datasets/model-training/prepared/")

predictor: PathwayPredictor | None = None

# Initialize your Vertex AI endpoint using the ID provided in your logs
ENDPOINT_NAME = "projects/507335899324/locations/us-central1/endpoints/3420955057720393728"
endpoint = aiplatform.Endpoint(ENDPOINT_NAME)


def download_model_from_gcs():
    """Downloads all model bundle files from GCS into /tmp on startup."""
    if MODEL_BUNDLE_PATH.exists() and any(MODEL_BUNDLE_PATH.iterdir()):
        print(f"[Orchestrator] Model bundle already present at {MODEL_BUNDLE_PATH}")
        return

    print(f"[Orchestrator] Downloading model bundle from gs://{GCS_MODEL_BUCKET}/{GCS_MODEL_BLOB_PREFIX}...")
    MODEL_BUNDLE_PATH.mkdir(parents=True, exist_ok=True)
    
    client = storage.Client()
    bucket = client.bucket(GCS_MODEL_BUCKET)
    blobs = list(bucket.list_blobs(prefix=GCS_MODEL_BLOB_PREFIX))
    
    if not blobs:
        raise RuntimeError(f"No model files found in GCS at prefix: {GCS_MODEL_BLOB_PREFIX}")

    for blob in blobs:
        rel_path = os.path.relpath(blob.name, GCS_MODEL_BLOB_PREFIX)
        if rel_path == "." or not rel_path:
            continue
        local_file_path = MODEL_BUNDLE_PATH / rel_path
        local_file_path.parent.mkdir(parents=True, exist_ok=True)
        
        print(f"Downloading {blob.name} -> {local_file_path}")
        blob.download_to_filename(str(local_file_path))
    
    print("[Orchestrator] Model download complete.")

# def download_datasets_from_gcs():
#     """Downloads prepared dataset CSVs from GCS into /tmp on startup if missing."""
#     if DATASET_BUNDLE_PATH.exists() and any(DATASET_BUNDLE_PATH.iterdir()):
#         print(f"[Orchestrator] Datasets already present at {DATASET_BUNDLE_PATH}")
#         return

#     print(f"[Orchestrator] Downloading datasets from gs://{GCS_MODEL_BUCKET}/{GCS_DATASET_PREFIX}...")
#     DATASET_BUNDLE_PATH.mkdir(parents=True, exist_ok=True)
    
#     client = storage.Client()
#     bucket = client.bucket(GCS_MODEL_BUCKET)
#     blobs = list(bucket.list_blobs(prefix=GCS_DATASET_PREFIX))
    
#     if not blobs:
#         raise RuntimeError(f"No dataset files found in GCS at prefix: {GCS_DATASET_PREFIX}")

#     for blob in blobs:
#         rel_path = os.path.relpath(blob.name, GCS_DATASET_PREFIX)
#         if rel_path == "." or not rel_path:
#             continue
#         local_file_path = DATASET_BUNDLE_PATH / rel_path
#         local_file_path.parent.mkdir(parents=True, exist_ok=True)
        
#         print(f"Downloading {blob.name} -> {local_file_path}")
#         blob.download_to_filename(str(local_file_path))
    
#     print("[Orchestrator] Dataset download complete.")

def get_predictor() -> PathwayPredictor:
    """Initialize PathwayPredictor using the downloaded GCS model bundle in /tmp."""
    global predictor
    if predictor is None:
        download_model_from_gcs()
        if not MODEL_BUNDLE_PATH.exists():
            raise RuntimeError(f"Model bundle directory not found at {MODEL_BUNDLE_PATH.resolve()}")
        predictor = PathwayPredictor(MODEL_BUNDLE_PATH)
    return predictor


@app.on_event("startup")
def startup_event():
    try:
        # download_datasets_from_gcs()
        get_predictor()
        print(f"[Orchestrator] Model loaded successfully from {MODEL_BUNDLE_PATH}")
    except Exception as exc:
        print(f"[Orchestrator] Model loading deferred/failed: {exc}")


class AnalyzeRequest(BaseModel):
    address: str = Field(min_length=1)
    proposed_work: str = Field(min_length=1)
    operating_mode: str = "BALANCED"


@app.get("/health")
def health():
    return {"status": "ok", "service": "orchestrator"}


def get_id_token(target_url: str) -> str:
    """Automatically fetch a Google Cloud OIDC token for authenticated service-to-service calls."""
    creds, _ = google.auth.default()
    auth_req = google.auth.transport.requests.Request()
    creds.refresh(auth_req)
    return creds.token


def execute_pipeline(address: str, proposed_work: str, operating_mode: str = "BALANCED") -> dict[str, Any]:
    """Execute the full pipeline across Cloud Run microservices."""
    
    # Step 1: Call property_resolver Cloud Run service securely
    resolved_property = {"input_address": address, "status": "fallback"}
    try:
        token = get_id_token(PROPERTY_RESOLVER_URL)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        res = requests.post(PROPERTY_RESOLVER_URL, json={"address": address}, headers=headers, timeout=25)
        if res.ok:
            resolved_property = res.json()
    except Exception as exc:
        print(f"Could not reach property_resolver at {PROPERTY_RESOLVER_URL}: {exc}")

    # Step 2: Run local feature preparation & CatBoost prediction via PathwayPredictor
    print("Preparing proposal and running local prediction...")
    proposal = prepare_proposal(address, proposed_work)
    # Vertex AI prediction request format requires instances
    # (Ensure your features are JSON-serializable, e.g., dict or list of dicts)
    instances = [proposal["model_inputs"]]
    
    try:
        print(f"Calling Vertex AI Endpoint: {ENDPOINT_NAME}")
        prediction_response = endpoint.predict(instances=instances)
        
        # Parse the prediction output based on your model's schema
        # predictions typically returns a list of outputs
        pred_result = prediction_response.predictions[0]
        
        prediction = {
            "commission_probability": pred_result.get("commission_probability", 0.0),
            "predicted_pathway": pred_result.get("predicted_pathway", "UNKNOWN"),
            "threshold": pred_result.get("threshold", 0.0),
            "operating_mode": operating_mode,
            "model_status": "VERTEX_AI_ENDPOINT"
        }
    except Exception as exc:
        print(f"Vertex AI endpoint prediction failed: {exc}")
        prediction = {
            "error": str(exc),
            "model_status": "FAILED"
        }

    # Step 3: Call rag_service Cloud Run service securely
    rag_data = {
        "retrieved_rules": "Service unreachable over network.",
        "retrieved_permits": "Service unreachable over network.",
        "report": "RAG service offline. Review pathway model completed successfully."
    }
    
    rag_payload = {
        "query": proposed_work,
        "property_context": {
            "address": resolved_property.get("normalized_address") or address,
            "borough": resolved_property.get("borough"),
            "block": resolved_property.get("block"),
            "lot": resolved_property.get("lot"),
            "bbl": resolved_property.get("bbl"),
            "designation_types": proposal["lookup"].get("designation_types", []),
        },
        "prediction": prediction,
    }

    try:
        token = get_id_token(RAG_SERVICE_URL)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        rag_res = requests.post(RAG_SERVICE_URL, json=rag_payload, headers=headers, timeout=60)
        if rag_res.ok:
            rag_data = rag_res.json()
        else:
            rag_data = {"report": f"RAG error: {rag_res.text}"}
    except Exception as exc:
        print(f"Could not reach rag_service at {RAG_SERVICE_URL}: {exc}")

    return {
        "property": proposal["property"],
        "lookup": proposal["lookup"],
        "prediction": prediction,
        "retrieved_evidence": {
            "rules": rag_data.get("retrieved_rules"),
            "permits": rag_data.get("retrieved_permits"),
        },
        "report": rag_data.get("report"),
    }


@app.post("/analyze")
def analyze(req: AnalyzeRequest) -> dict[str, Any]:
    try:
        return execute_pipeline(req.address, req.proposed_work, req.operating_mode)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))