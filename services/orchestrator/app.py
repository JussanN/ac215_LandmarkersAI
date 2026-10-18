"""Orchestrator Gateway — coordinates Property Resolution, ML Pathway Prediction, and RAG.
  Browser/Client  --localhost:8080-->  orchestrator  --http://property_resolver:8000--> property_resolver
                                                     --http://rag_service:8001-->       rag_service
"""
import os
import sys
import json
from pathlib import Path
from typing import Any
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor

app = FastAPI(title="LandmarkersAI Orchestrator", version="0.1.0")

PROPERTY_RESOLVER_HOST = os.environ.get("PROPERTY_RESOLVER_HOST", "property_resolver")
PROPERTY_RESOLVER_PORT = int(os.environ.get("PROPERTY_RESOLVER_PORT", "8000"))
PROPERTY_RESOLVER_URL = f"http://{PROPERTY_RESOLVER_HOST}:{PROPERTY_RESOLVER_PORT}/resolve"

RAG_SERVICE_HOST = os.environ.get("RAG_SERVICE_HOST", "rag_service")
RAG_SERVICE_PORT = int(os.environ.get("RAG_SERVICE_PORT", "8001"))
RAG_SERVICE_URL = f"http://{RAG_SERVICE_HOST}:{RAG_SERVICE_PORT}/query"

MODEL_BUNDLE_PATH = Path(os.environ.get("MODEL_BUNDLE_PATH", "artifacts/models/lpc_pathway/prototype-2025-v1"))

predictor: PathwayPredictor | None = None


def get_predictor() -> PathwayPredictor:
    """Lazy load or return initialized CatBoost predictor."""
    global predictor
    if predictor is None:
        if not MODEL_BUNDLE_PATH.exists():
            raise RuntimeError(f"Model bundle directory not found at {MODEL_BUNDLE_PATH.resolve()}")
        predictor = PathwayPredictor(MODEL_BUNDLE_PATH)
    return predictor


@app.on_event("startup")
def startup_event():
    try:
        get_predictor()
        print(f"[Orchestrator] Loaded model from {MODEL_BUNDLE_PATH}")
    except Exception as exc:
        print(f"[Orchestrator] Model loading deferred: {exc}")


class AnalyzeRequest(BaseModel):
    address: str = Field(min_length=1)
    proposed_work: str = Field(min_length=1)
    operating_mode: str = "BALANCED"


@app.get("/health")
def health():
    return {"status": "ok", "service": "orchestrator"}


def execute_pipeline(address: str, proposed_work: str, operating_mode: str = "BALANCED") -> dict[str, Any]:
    """Execute the full pipeline across Docker network ports."""
    # Step 1: Call property_resolver container on its internal port
    try:
        res = requests.post(PROPERTY_RESOLVER_URL, json={"address": address}, timeout=25)
        resolved_property = res.json() if res.ok else {"input_address": address, "status": "fallback"}
    except Exception as exc:
        print(f"Could not reach property_resolver at {PROPERTY_RESOLVER_URL}: {exc}")
        resolved_property = {"input_address": address, "status": "offline_fallback"}

    # Step 2: Run local feature preparation & CatBoost prediction
    print(f"preparing proposal...")
    proposal = prepare_proposal(address, proposed_work)
    pred_instance = get_predictor()
    prediction = pred_instance.predict(proposal["model_inputs"], operating_mode=operating_mode)

    # Step 3: Call rag_service container on its internal port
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
        rag_res = requests.post(RAG_SERVICE_URL, json=rag_payload, timeout=60)
        rag_data = rag_res.json() if rag_res.ok else {"report": f"RAG error: {rag_res.text}"}
    except Exception as exc:
        print(f"Could not reach rag_service at {RAG_SERVICE_URL}: {exc}")
        rag_data = {
            "retrieved_rules": "Service unreachable over network.",
            "retrieved_permits": "Service unreachable over network.",
            "report": "RAG service offline. Review pathway model completed successfully."
        }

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


if __name__ == "__main__":
    test_addr = sys.argv[1] if len(sys.argv) > 1 else "420 West 45th St, New York, NY"
    test_work = sys.argv[2] if len(sys.argv) > 2 else "Replace historic windows on primary facade"
    print(f"Running pipeline for: {test_addr} | {test_work}")
    result = execute_pipeline(test_addr, test_work)
    print("\n" + "=" * 70)
    print("FINAL REPORT")
    print("=" * 70)

    # Print the Gemini report as plain Markdown text,
    print(result.get("report", "No report was generated."))

    print("=" * 70)
