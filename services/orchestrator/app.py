import os
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import google.auth.transport.requests
from google.cloud import aiplatform
from google.oauth2 import id_token

from data.preparation.prepare_proposal import prepare_proposal

app = FastAPI(title="LandmarkersAI Orchestrator", version="0.1.0")


# Deployment configuration
DEPLOYMENT_MODE = os.environ.get("DEPLOYMENT_MODE", "cloud").lower()

if DEPLOYMENT_MODE not in {"local", "cloud"}:
    raise ValueError(f"Invalid DEPLOYMENT_MODE: {DEPLOYMENT_MODE}")


# Microservice URLs
PROPERTY_RESOLVER_URL = os.environ.get(
    "PROPERTY_RESOLVER_URL",
    "http://property_resolver:8000/resolve"
    if DEPLOYMENT_MODE == "local"
    else "https://property-resolver-service-ms3-507335899324.us-central1.run.app/resolve"
)

RAG_SERVICE_URL = os.environ.get(
    "RAG_SERVICE_URL",
    "http://rag_service:8001/query"
    if DEPLOYMENT_MODE == "local"
    else "https://rag-service-ms3-507335899324.us-central1.run.app/query"
)


# Vertex AI configuration
ENDPOINT_NAME = os.environ.get(
    "VERTEX_ENDPOINT_NAME",
    "projects/apcomp-215-508000/locations/us-central1/endpoints/9151433739828461568"
)


# Local model configuration
MODEL_BUNDLE_PATH = Path(
    os.environ.get(
        "MODEL_BUNDLE_PATH",
        "artifacts/models/lpc_pathway/prototype-2025-v1"
    )
)


# Lazy initialization of cloud and local predictors
_endpoint: aiplatform.Endpoint | None = None
_predictor = None


def get_vertex_endpoint() -> aiplatform.Endpoint:
    """Lazy initialize the cross-project Vertex AI endpoint."""
    global _endpoint

    if _endpoint is None:
        aiplatform.init(
            project="apcomp-215-508000",
            location="us-central1"
        )
        _endpoint = aiplatform.Endpoint(ENDPOINT_NAME)

    return _endpoint


def get_predictor():
    """Lazy initialize the local CatBoost predictor."""
    global _predictor

    if _predictor is None:
        from modeling.predictor import PathwayPredictor

        if not MODEL_BUNDLE_PATH.exists():
            raise RuntimeError(
                f"Model bundle directory not found at "
                f"{MODEL_BUNDLE_PATH.resolve()}"
            )

        _predictor = PathwayPredictor(MODEL_BUNDLE_PATH)

    return _predictor


@app.get("/health")
def health():
    return {"status": "ok", "service": "orchestrator"}


class AnalyzeRequest(BaseModel):
    address: str = Field(min_length=1)
    proposed_work: str = Field(min_length=1)
    operating_mode: str = "BALANCED"


def get_id_token(target_url: str) -> str:
    """Fetch a Google Cloud OIDC token for authenticated service calls."""
    auth_req = google.auth.transport.requests.Request()
    token = id_token.fetch_id_token(auth_req, target_url)
    return token


def get_service_headers(target_url: str) -> dict[str, str]:
    """Return request headers based on the deployment mode."""
    headers = {
        "Content-Type": "application/json"
    }

    if DEPLOYMENT_MODE == "cloud":
        token = get_id_token(target_url)
        headers["Authorization"] = f"Bearer {token}"

    return headers


def execute_pipeline(
    address: str,
    proposed_work: str,
    operating_mode: str = "BALANCED"
) -> dict[str, Any]:
    """Execute the full pipeline using local or cloud services."""

    print(f"Executing pipeline in {DEPLOYMENT_MODE} mode...")

    # Step 1: Call Property Resolver service
    resolved_property = {
        "input_address": address,
        "status": "fallback"
    }

    try:
        headers = get_service_headers(PROPERTY_RESOLVER_URL)

        res = requests.post(
            PROPERTY_RESOLVER_URL,
            json={"address": address},
            headers=headers,
            timeout=25
        )

        if res.ok:
            resolved_property = res.json()

    except Exception as exc:
        print(
            f"Could not reach property_resolver at "
            f"{PROPERTY_RESOLVER_URL}: {exc}"
        )

    # Step 2: Run feature preparation and model prediction
    print("Preparing proposal...")
    proposal = prepare_proposal(address, proposed_work)

    try:
        if DEPLOYMENT_MODE == "local":
            # Local CatBoost model inference
            print("Running local CatBoost prediction...")

            predictor = get_predictor()

            pred_result = predictor.predict(
                proposal["model_inputs"],
                operating_mode=operating_mode
            )

            model_status = "LOCAL_MODEL"

        else:
            # Vertex AI endpoint inference
            print("Calling Vertex AI Endpoint...")

            endpoint = get_vertex_endpoint()
            instances = [proposal["model_inputs"]]

            prediction_response = endpoint.predict(
                instances=instances
            )

            pred_result = prediction_response.predictions[0]

            model_status = "VERTEX_AI_ENDPOINT"

        prediction = {
            "commission_probability": pred_result.get(
                "commission_probability", 0.0
            ),
            "predicted_pathway": pred_result.get(
                "predicted_pathway", "UNKNOWN"
            ),
            "threshold": pred_result.get(
                "threshold", 0.0
            ),
            "operating_mode": operating_mode,
            "model_status": model_status
        }

    except Exception as exc:
        print(f"Model prediction failed: {exc}")

        prediction = {
            "error": str(exc),
            "model_status": "FAILED"
        }

    # Step 3: Call RAG service
    rag_data = {
        "retrieved_rules": "Service unreachable over network.",
        "retrieved_permits": "Service unreachable over network.",
        "report": (
            "RAG service offline. "
            "Review pathway model completed successfully."
            if prediction["model_status"] != "FAILED"
            else "RAG service offline. Review pathway prediction also failed."
        )
    }

    rag_payload = {
        "query": proposed_work,
        "property_context": {
            "address": (
                resolved_property.get("normalized_address")
                or address
            ),
            "borough": resolved_property.get("borough"),
            "block": resolved_property.get("block"),
            "lot": resolved_property.get("lot"),
            "bbl": resolved_property.get("bbl"),
            "designation_types": proposal["lookup"].get(
                "designation_types", []
            ),
        },
        "prediction": prediction,
    }

    try:
        headers = get_service_headers(RAG_SERVICE_URL)

        rag_res = requests.post(
            RAG_SERVICE_URL,
            json=rag_payload,
            headers=headers,
            timeout=60
        )

        if rag_res.ok:
            rag_data = rag_res.json()
        else:
            rag_data = {
                "report": f"RAG error: {rag_res.text}"
            }

    except Exception as exc:
        print(
            f"Could not reach rag_service at "
            f"{RAG_SERVICE_URL}: {exc}"
        )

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
        return execute_pipeline(
            req.address,
            req.proposed_work,
            req.operating_mode
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc)
        )