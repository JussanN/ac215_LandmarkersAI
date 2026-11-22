from __future__ import annotations

import json
import os
from math import isfinite
from pathlib import Path
from time import sleep
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import google.auth
import google.auth.transport.requests
from google.api_core.exceptions import ServiceUnavailable
from google.oauth2 import id_token

from data.preparation.prepare_proposal import prepare_proposal
from modeling.model_features import ModelFeatureTransformer

if TYPE_CHECKING:
    from google.cloud import aiplatform

app = FastAPI(title="LandmarkersAI Orchestrator", version="0.1.0")

PROPERTY_RESOLVER_URL = os.environ.get(
    "PROPERTY_RESOLVER_URL", 
    "https://property-resolver-service-ms3-507335899324.us-central1.run.app/resolve"
)
RAG_SERVICE_URL = os.environ.get(
    "RAG_SERVICE_URL", 
    "https://rag-service-ms3-507335899324.us-central1.run.app/query"
)

ENDPOINT_NAME = os.environ.get(
    "ENDPOINT_NAME",
    "projects/apcomp-215-508000/locations/us-central1/endpoints/9151433739828461568",
)

GCS_MODEL_BUCKET = os.environ.get("GCS_MODEL_BUCKET", "landmarkersai")
GCS_MODEL_BLOB_PREFIX = os.environ.get("GCS_MODEL_BLOB_PREFIX", "models/model/")


_endpoint: aiplatform.Endpoint | None = None

def get_vertex_endpoint() -> aiplatform.Endpoint:
    """Lazy initialize the cross-project Vertex AI endpoint."""
    global _endpoint
    if _endpoint is None:
        from google.cloud import aiplatform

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
    # Cloud Run checks the service origin as its audience, without the route path.
    target = urlsplit(target_url)
    audience = f"{target.scheme}://{target.netloc}"
    token = id_token.fetch_id_token(auth_req, audience)
    return token


def service_headers(target_url: str) -> dict[str, str]:
    """Authenticate HTTPS services while allowing configured local HTTP services."""
    headers = {"Content-Type": "application/json"}
    if urlsplit(target_url).scheme == "https":
        headers["Authorization"] = f"Bearer {get_id_token(target_url)}"
    return headers


def evidence_available(value: Any) -> bool:
    """Recognize actual evidence in responses from the earlier RAG service."""
    if not isinstance(value, str) or not value.strip():
        return False
    text = value.strip()
    placeholders = {
        "no rules found.",
        "no permits found.",
        "service unreachable over network.",
        "n/a",
    }
    return text.casefold() not in placeholders and not text.startswith(
        ("RAG error:", "RAG service offline.")
    )


def rag_component_status(rag_data: dict[str, Any], http_ok: bool) -> dict[str, str]:
    """Read the new status fields and conservatively support the M3 response."""
    evidence_count = sum(
        evidence_available(rag_data.get(field))
        for field in ("retrieved_rules", "retrieved_permits")
    )
    retrieval = ("unavailable", "partial", "available")[evidence_count]
    declared_retrieval = rag_data.get("retrieval_status")
    if declared_retrieval in {"available", "partial", "unavailable"}:
        retrieval = declared_retrieval

    report = rag_data.get("report")
    report_status = "failed"
    if (
        http_ok
        and not rag_data.get("error")
        and retrieval != "unavailable"
        and isinstance(report, str)
        and report.strip()
    ):
        if report.startswith("Prediction unavailable."):
            report_status = "skipped"
        elif not report.startswith(("RAG error:", "RAG service offline.")):
            report_status = "generated"
    declared_report = rag_data.get("report_status")
    if declared_report in {"generated", "skipped", "failed"}:
        report_status = declared_report
    # An HTTP failure cannot be presented as a completed generated report.
    if not http_ok and report_status == "generated":
        report_status = "failed"
    return {"retrieval": retrieval, "report": report_status}


def classifier_inputs(model_inputs: dict, schema_path: str | None) -> tuple[dict, bool]:
    """Project one known taxonomy/schema mismatch for an explicitly selected model bundle."""
    front = "facade_locations_front_facade"
    column = "feature_work_tokens"
    value = model_inputs.get(column)
    if not schema_path or not isinstance(value, str):
        return model_inputs, False
    tokens = [token.strip() for token in value.split(";") if token.strip()]
    if front not in tokens:
        return model_inputs, False

    schema = ModelFeatureTransformer.from_dict(json.loads(Path(schema_path).read_text()))
    if (schema.schema_version != "1.0.0" or schema.work_token_column != column
            or front in schema.work_tokens or front in schema.model_features):
        return model_inputs, False
    remaining = [token for token in tokens if token != front]
    if not remaining or set(remaining).difference(schema.work_tokens):
        return model_inputs, False

    return {**model_inputs, column: "; ".join(remaining)}, True


def execute_pipeline(address: str, proposed_work: str, operating_mode: str = "BALANCED") -> dict[str, Any]:
    """Execute the full pipeline across Cloud Run microservices and Vertex AI."""
    
    # Step 1: Call property_resolver Cloud Run service securely
    resolved_property = {"input_address": address, "status": "fallback"}
    try:
        headers = service_headers(PROPERTY_RESOLVER_URL)
        res = requests.post(PROPERTY_RESOLVER_URL, json={"address": address}, headers=headers, timeout=25)
        if res.ok:
            resolved_property = res.json()
    except Exception as exc:
        print(f"Could not reach property_resolver at {PROPERTY_RESOLVER_URL}: {exc}")

    # Step 2: Run local feature preparation & Vertex AI Endpoint prediction
    print("Preparing proposal and calling Vertex AI Endpoint...")
    proposal = prepare_proposal(address, proposed_work)
    front_facade_omitted = False

    try:
        model_inputs, front_facade_omitted = classifier_inputs(
            proposal["model_inputs"], os.environ.get("LANDMARKERS_CLASSIFIER_SCHEMA")
        )
        instances = [model_inputs]
        endpoint = get_vertex_endpoint()
        try:
            prediction_response = endpoint.predict(instances=instances)
        except ServiceUnavailable:
            print("Vertex prediction returned 503; retrying the same model inputs once.")
            sleep(1)
            prediction_response = endpoint.predict(instances=instances, timeout=15)
        pred_result = prediction_response.predictions[0]
        probability = pred_result.get("commission_probability")
        pathway = pred_result.get("predicted_pathway")
        if (
            type(probability) not in (int, float)
            or not isfinite(probability)
            or not 0 <= probability <= 1
            or not isinstance(pathway, str)
            or not pathway.strip()
            or pathway.strip().upper() == "UNKNOWN"
            or pred_result.get("error")
            or str(pred_result.get("model_status", "")).strip().upper() == "FAILED"
        ):
            raise ValueError("Vertex returned an unusable review-pathway prediction")
        
        prediction = {
            "commission_probability": probability,
            "predicted_pathway": pathway,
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
    rag_data = {}
    rag_http_ok = False
    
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
        headers = service_headers(RAG_SERVICE_URL)
        rag_res = requests.post(RAG_SERVICE_URL, json=rag_payload, headers=headers, timeout=60)
        response_body = rag_res.json()
        if not isinstance(response_body, dict):
            raise ValueError("RAG returned a JSON value outside the response contract")
        rag_data = response_body
        rag_http_ok = rag_res.ok
    except Exception as exc:
        print(f"Could not reach rag_service at {RAG_SERVICE_URL}: {exc}")

    component_status = {
        "prediction": "unavailable" if prediction["model_status"] == "FAILED" else "available",
        **rag_component_status(rag_data, rag_http_ok),
    }
    warnings = []
    if front_facade_omitted:
        warnings.append("FRONT_FACADE_NOT_MODELED")
    if component_status["prediction"] == "unavailable":
        warnings.append("PREDICTION_UNAVAILABLE")
    if component_status["retrieval"] == "partial":
        warnings.append("RAG_EVIDENCE_PARTIAL")
    if component_status["retrieval"] == "unavailable":
        warnings.append("RAG_EVIDENCE_UNAVAILABLE")
    if component_status["report"] == "failed":
        warnings.append("REPORT_UNAVAILABLE")
    if component_status["report"] == "skipped":
        warnings.append("REPORT_SKIPPED")

    return {
        "property": proposal["property"],
        "lookup": proposal["lookup"],
        "prediction": prediction,
        "retrieved_evidence": {
            "rules": rag_data.get("retrieved_rules"),
            "permits": rag_data.get("retrieved_permits"),
            "matches": rag_data.get("matches", {"rule": [], "permit": []}),
            "index": rag_data.get("index"),
        },
        "report": rag_data.get("report") if component_status["report"] != "failed" else None,
        "component_status": component_status,
        "warnings": warnings,
    }


@app.post("/analyze")
def analyze(req: AnalyzeRequest) -> dict[str, Any]:
    try:
        return execute_pipeline(req.address, req.proposed_work, req.operating_mode)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
