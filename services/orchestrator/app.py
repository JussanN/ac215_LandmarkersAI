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
from google.cloud import aiplatform
from google.cloud import storage
from google.oauth2 import id_token

from data.preparation.prepare_proposal import prepare_proposal

app = FastAPI(title="LandmarkersAI Orchestrator", version="0.1.0")

PROPERTY_RESOLVER_URL = os.environ.get(
    "PROPERTY_RESOLVER_URL", 
    "https://property-resolver-service-507335899324.us-central1.run.app/resolve"
)
RAG_SERVICE_URL = os.environ.get(
    "RAG_SERVICE_URL", 
    "https://rag-service-test-liam-507335899324.us-central1.run.app/query"
)

ENDPOINT_NAME = "projects/apcomp-215-508000/locations/us-central1/endpoints/9151433739828461568"

GCS_MODEL_BUCKET = os.environ.get("GCS_MODEL_BUCKET", "landmarkersai")
GCS_MODEL_BLOB_PREFIX = os.environ.get("GCS_MODEL_BLOB_PREFIX", "models/model/")


_endpoint: aiplatform.Endpoint | None = None

def get_vertex_endpoint() -> aiplatform.Endpoint:
    """Lazy initialize the cross-project Vertex AI endpoint."""
    global _endpoint
    if _endpoint is None:
        aiplatform.init(project="apcomp-215-508000", location="us-central1")
        _endpoint = aiplatform.Endpoint(ENDPOINT_NAME)
    return _endpoint


@app.get("/health")
def health():
    return {"status": "ok", "service": "orchestrator"}


class AnalyzeRequest(BaseModel):
    address: str = Field(min_length=1)
    proposed_work: str = Field(min_length=1)
    operating_mode: str = "BALANCED"


def get_id_token(target_url: str) -> str:
    """Automatically fetch a Google Cloud OIDC token for authenticated service-to-service calls."""
    auth_req = google.auth.transport.requests.Request()
    # This ensures the token is minted specifically for the destination service URL
    token = id_token.fetch_id_token(auth_req, target_url)
    return token


def execute_pipeline(address: str, proposed_work: str, operating_mode: str = "BALANCED") -> dict[str, Any]:
    """Execute the full pipeline across Cloud Run microservices and Vertex AI."""
    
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

    # Step 2: Run local feature preparation & Vertex AI Endpoint prediction
    print("Preparing proposal and calling Vertex AI Endpoint...")
    proposal = prepare_proposal(address, proposed_work)
    instances = [proposal["model_inputs"]]

    
    try:
        endpoint = get_vertex_endpoint()
        prediction_response = endpoint.predict(instances=instances)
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