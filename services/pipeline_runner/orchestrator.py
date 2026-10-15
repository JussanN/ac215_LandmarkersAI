"""Application-level orchestration for the LandmarkersAI workflow."""

import os
from functools import lru_cache
from pathlib import Path

import httpx

from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor


PROPERTY_RESOLVER_URL = os.getenv(
    "PROPERTY_RESOLVER_URL",
    "http://property-resolver:8000",
).rstrip("/")

RAG_URL = os.getenv(
    "RAG_URL",
    "http://rag:8000",
).rstrip("/")

MODEL_BUNDLE = Path(
    os.getenv(
        "MODEL_BUNDLE",
        "/app/artifacts/models/lpc_pathway/prototype-2025-v1",
    )
)


class OrchestrationError(RuntimeError):
    """Raised when a required service or workflow step fails."""


@lru_cache
def get_predictor() -> PathwayPredictor:
    """Load the model once and reuse it across requests."""
    return PathwayPredictor(MODEL_BUNDLE)


def resolve_property(address: str) -> dict:
    """Call the property-resolver container."""
    try:
        response = httpx.post(
            f"{PROPERTY_RESOLVER_URL}/resolve",
            json={"address": address},
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()

    except (httpx.HTTPError, ValueError) as error:
        raise OrchestrationError(
            "The property-resolver service failed."
        ) from error

    if result.get("status") != "resolved":
        raise OrchestrationError(
            result.get("message", "The address could not be resolved.")
        )

    return result


def query_rag(
    proposed_work: str,
    proposal: dict,
    prediction: dict,
    property_data: dict,
) -> dict:
    """Call the RAG container."""
    try:
        response = httpx.post(
            f"{RAG_URL}/query",
            json={
                "query": proposed_work,
                "property_context": {
                    "source": "property-resolver",
                    "resolver_result": property_data,
                    "prepared_proposal": proposal,
                },
                "prediction": prediction,
            },
            timeout=120,
        )
        response.raise_for_status()
        return response.json()

    except (httpx.HTTPError, ValueError) as error:
        raise OrchestrationError(
            "The RAG service failed."
        ) from error


def run_landmarkers_ai_workflow(
    address: str,
    proposed_work: str,
    operating_mode: str = "BALANCED",
) -> dict:
    """
    Run the complete LandmarkersAI workflow:

    1. Resolve the property through the property-resolver service.
    2. Prepare model inputs using the existing preparation code.
    3. Run the local pathway prediction model.
    4. Query the RAG service.
    5. Return the final report.
    """

    # Step 1: Call property-resolver through Docker Compose networking.
    property_data = resolve_property(address)

    # Step 2: Use the existing preparation function.
    #
    # This function performs its own GeoSearch resolution internally
    # because data/preparation is intentionally unchanged.
    proposal = prepare_proposal(
        address,
        proposed_work,
    )

    # Step 3: Load the model once and run prediction.
    predictor = get_predictor()

    prediction = predictor.predict(
        proposal["model_inputs"],
        operating_mode=operating_mode,
    )

    # Step 4: Query RAG through Docker Compose networking.
    rag_result = query_rag(
        proposed_work=proposed_work,
        proposal=proposal,
        prediction=prediction,
        property_data=property_data,
    )

    # Step 5: Assemble the complete response.
    return {
        "property": proposal["property"],
        "lookup": proposal["lookup"],
        "model_inputs": proposal["model_inputs"],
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