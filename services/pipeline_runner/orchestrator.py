"""Run the complete pipeline inside one container."""

import json
import os
from pathlib import Path

import httpx

from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor


RAG_URL = os.getenv("RAG_URL", "http://rag:8000")

MODEL_BUNDLE = Path(
    os.getenv(
        "MODEL_BUNDLE",
        "/app/artifacts/models/lpc_pathway/prototype-2025-v1",
    )
)

ADDRESS = os.getenv(
    "ADDRESS",
    "350 5th Ave, New York, NY",
)

PROPOSED_WORK = os.getenv(
    "PROPOSED_WORK",
    "Replace six existing windows with double-pane windows.",
)

OPERATING_MODE = os.getenv("OPERATING_MODE", "BALANCED")


def run_pipeline() -> dict:
    print("Preparing proposal...")

    # This function already performs address resolution,
    # property matching, and model-input preparation.
    proposal = prepare_proposal(
        ADDRESS,
        PROPOSED_WORK,
    )

    print("Running CatBoost prediction...")

    predictor = PathwayPredictor(MODEL_BUNDLE)

    prediction = predictor.predict(
        proposal["model_inputs"],
        operating_mode=OPERATING_MODE,
    )

    print("Calling RAG service...")

    rag_payload = {
        "query": f"{ADDRESS}: {PROPOSED_WORK}",
        "property_context": {
            "input_address": ADDRESS,
            "proposed_work": PROPOSED_WORK,
            "prepared_proposal": proposal,
        },
        "prediction": prediction,
    }

    response = httpx.post(
        f"{RAG_URL}/query",
        json=rag_payload,
        timeout=300,
    )

    response.raise_for_status()
    rag_result = response.json()

    return {
        "property": proposal["property"],
        "lookup": proposal["lookup"],
        "prediction": prediction,
        "retrieved_evidence": rag_result.get("evidence", []),
        "final_report": rag_result.get("answer"),
        "rag_metadata": {
            "trace_id": rag_result.get("trace_id"),
            "status": rag_result.get("status"),
            "validation": rag_result.get("validation"),
            "warnings": rag_result.get("warnings", []),
            "versions": rag_result.get("versions", {}),
        },
    }


if __name__ == "__main__":
    result = run_pipeline()

    print("\n" + "=" * 60)
    print("FINAL LANDMARKERS AI REPORT")
    print("=" * 60)
    print(json.dumps(result, indent=2, ensure_ascii=False))