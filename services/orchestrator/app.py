# Defer type annotations so the Vertex SDK can be imported only when a prediction needs it.
from __future__ import annotations

# Decode the verified classifier schema before projecting work tokens.
import json
import hashlib
import re

# Read configured resolver, RAG and Vertex destinations at runtime.
import os

# Reject non-finite endpoint probabilities before constructing a prediction.
from math import isfinite

# Resolve artifact and service paths with filesystem-aware operations.
from pathlib import Path

# Wait briefly before the one permitted model-server retry.
from time import sleep

# Describe mixed response data and enable SDK imports used only for type checking.
from typing import TYPE_CHECKING, Any

# Separate the service origin used for Cloud Run tokens from the route path.
from urllib.parse import urlsplit

# Send JSON requests to the resolver and the retrieval service.
import requests

# Register the analysis routes and expose unhandled pipeline failures as HTTP errors.
from fastapi import FastAPI, HTTPException

# Validate incoming proposal fields at the FastAPI boundary.
from pydantic import BaseModel, ConfigDict, Field

# Load the Google authentication package used by the service-token transport.
import google.auth

# Use the HTTP transport expected by Google identity-token acquisition.
import google.auth.transport.requests
from google.auth.exceptions import GoogleAuthError

# Identify a temporarily unavailable model server for the bounded retry.
from google.api_core.exceptions import ServiceUnavailable

# Mint a service identity token for authenticated downstream HTTPS calls.
from google.oauth2 import id_token

# Build the shared property lookup and classifier features from the proposal text.
from data.preparation.prepare_proposal import prepare_proposal
from services.property_resolver.schemas import PropertyResolution

# Load the model transformer that defines accepted token vocabulary and trained columns.
from modeling.model_features import ModelFeatureTransformer

# Let type checkers inspect the SDK endpoint without initializing it on application startup.
if TYPE_CHECKING:
    # Make the endpoint type available while checking annotations.
    from google.cloud import aiplatform

# Create the FastAPI application that serves health checks and proposal analyses.
app = FastAPI(title="LandmarkersAI Orchestrator", version="0.1.0")
KUBERNETES = os.environ.get("LANDMARKERS_DEPLOYMENT") == "kubernetes"


def required_kubernetes_setting(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Kubernetes deployment requires {name}")
    return value


def internal_service_url(value: str, route: str) -> bool:
    target = urlsplit(value)
    host = target.hostname or ""
    cluster_host = bool(host) and (("." not in host and host != "localhost") or host.endswith(".svc.cluster.local"))
    return target.scheme == "http" and cluster_host and target.path == route


if KUBERNETES:
    for setting in (
        "PROPERTY_RESOLVER_URL",
        "RAG_SERVICE_URL",
        "ENDPOINT_NAME",
        "GOOGLE_CLOUD_PROJECT",
        "VERTEX_LOCATION",
        "LANDMARKERS_CLASSIFIER_SCHEMA",
        "LANDMARKERS_CLASSIFIER_SCHEMA_SHA256",
    ):
        required_kubernetes_setting(setting)
    for setting, route in (("PROPERTY_RESOLVER_URL", "/resolve"), ("RAG_SERVICE_URL", "/query")):
        if not internal_service_url(os.environ[setting], route):
            raise ValueError(f"{setting} must be an internal HTTP {route} URL")
    project = os.environ["GOOGLE_CLOUD_PROJECT"]
    location = os.environ["VERTEX_LOCATION"]
    if not re.fullmatch(
        rf"projects/{re.escape(project)}/locations/{re.escape(location)}/endpoints/\d+", os.environ["ENDPOINT_NAME"]
    ):
        raise ValueError("ENDPOINT_NAME must match the configured Vertex project and location")


def verified_schema() -> dict:
    path = required_kubernetes_setting("LANDMARKERS_CLASSIFIER_SCHEMA")
    expected = required_kubernetes_setting("LANDMARKERS_CLASSIFIER_SCHEMA_SHA256")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("LANDMARKERS_CLASSIFIER_SCHEMA_SHA256 must be a SHA-256 digest")
    content = Path(path).read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError("Mounted classifier schema does not match the release digest")
    schema = json.loads(content)
    if (
        not isinstance(schema, dict)
        or schema.get("schema_version") != "1.0.0"
        or schema.get("work_token_column") != "feature_work_tokens"
    ):
        raise ValueError("Mounted classifier schema is incompatible with the adapter")
    ModelFeatureTransformer.from_dict(schema)
    return schema


# Select the address service at startup so Compose can point it at the resolver container.
PROPERTY_RESOLVER_URL = os.environ.get(
    # Read the local or deployed resolver override.
    "PROPERTY_RESOLVER_URL",
    # Use the deployed MS3 resolver when there is no override.
    "https://property-resolver-service-ms3-507335899324.us-central1.run.app/resolve",
    # Finish choosing the resolver route.
)
# Select the retrieval and generation route once during startup.
RAG_SERVICE_URL = os.environ.get(
    # Read the environment override supplied by the Compose network.
    "RAG_SERVICE_URL",
    # Use the deployed MS3 RAG URL by default.
    "https://rag-service-ms3-507335899324.us-central1.run.app/query",
    # Finish choosing the RAG route.
)

# Resolve the model endpoint independently of the local HTTP services.
ENDPOINT_NAME = os.environ.get(
    # Allow the deployment to be selected by resource name.
    "ENDPOINT_NAME",
    # Default to the team's existing us-central1 prediction endpoint.
    "projects/apcomp-215-508000/locations/us-central1/endpoints/5100498651566833664",
    # Finish resolving the classifier endpoint resource.
)

# Read the configured model artifact bucket with the team bucket as its default.
GCS_MODEL_BUCKET = os.environ.get("GCS_MODEL_BUCKET", "landmarkersai")
# Read the object prefix used to locate the model bundle.
GCS_MODEL_BLOB_PREFIX = os.environ.get("GCS_MODEL_BLOB_PREFIX", "models/model/")


# Keep one lazily constructed endpoint client per server process.
_endpoint: aiplatform.Endpoint | None = None


# Initialize the Google client on demand so readiness checks can run offline.
# Reuse the Vertex client across proposals and defer its creation until the first prediction.
def get_vertex_endpoint() -> aiplatform.Endpoint:
    # Document the endpoint client's lazy initialization contract.
    """Lazy initialize the cross-project Vertex AI endpoint."""
    # Allow this function to populate the process-wide client cache.
    global _endpoint
    # Construct a client only on a cache miss.
    if _endpoint is None:
        # Load the runtime Vertex SDK on the prediction path.
        from google.cloud import aiplatform

        # Initialize the SDK with the training team's project and serving region.
        aiplatform.init(
            project=os.environ.get("GOOGLE_CLOUD_PROJECT", "apcomp-215-508000"),
            location=os.environ.get("VERTEX_LOCATION", "us-central1"),
        )
        # Bind the SDK endpoint object to the selected model resource.
        _endpoint = aiplatform.Endpoint(ENDPOINT_NAME)
    # Hand the reusable client to the prediction stage.
    return _endpoint


# Expose the process health check for Compose startup ordering.
@app.get("/health")
# Give readiness probes a lightweight response handler.
def health():
    # Identify the responding service without starting a model or retrieval job.
    return {"status": "ok", "service": "orchestrator"}


@app.get("/livez")
def livez():
    return health()


@app.get("/readyz")
def readyz():
    if KUBERNETES:
        try:
            verified_schema()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise HTTPException(503, f"Classifier schema is unavailable: {exc}") from exc
    return health()


# Validate the JSON shape sent by Research Desk to the shared orchestrator.
class AnalyzeRequest(BaseModel):
    # Reject whitespace-only fields before contacting any dependency.
    model_config = ConfigDict(str_strip_whitespace=True)
    # Require a supplied address of at least one character.
    address: str = Field(min_length=1)
    # Require at least one character describing the proposed work.
    proposed_work: str = Field(min_length=1)
    # Select the balanced review policy when the caller omits its mode label.
    operating_mode: str = "BALANCED"


# Authenticate remote service calls with credentials resolved by the Google library.
# Obtain an identity token scoped to the intended remote service.
def get_id_token(target_url: str) -> str:
    # Document how authenticated downstream calls obtain their credential.
    """Automatically fetch a Google Cloud OIDC token for authenticated service-to-service calls."""
    # Construct the Google authentication transport for the token exchange.
    auth_req = google.auth.transport.requests.Request()
    # Cloud Run checks the service origin as its audience, without the route path.
    # Separate the URL authority from its route.
    target = urlsplit(target_url)
    # Use the service origin as the audience expected by Cloud Run.
    audience = f"{target.scheme}://{target.netloc}"
    # Ask the credential provider for an identity token for this audience.
    token = id_token.fetch_id_token(auth_req, audience)
    # Supply the token to the HTTP header builder.
    return token


# Prepare headers appropriate for the configured downstream URL.
def service_headers(target_url: str) -> dict[str, str]:
    # Document the distinction between local HTTP and authenticated HTTPS calls.
    """Authenticate HTTPS services while allowing configured local HTTP services."""
    # Declare JSON for both local and deployed service requests.
    headers = {"Content-Type": "application/json"}
    # Attach credentials only when the target uses HTTPS.
    if urlsplit(target_url).scheme == "https":
        # Send a bearer token minted for this target's origin.
        headers["Authorization"] = f"Bearer {get_id_token(target_url)}"
    # Return the headers used for this one service request.
    return headers


# Filter legacy failure strings before describing a result as retrieved evidence.
# Decide whether an older RAG response actually contains material to display.
def evidence_available(value: Any) -> bool:
    # Document the legacy text-field compatibility check.
    """Recognize actual evidence in responses from the earlier RAG service."""
    # Treat absent, blank or non-text payloads as missing evidence.
    if not isinstance(value, str) or not value.strip():
        # Mark that evidence field unavailable.
        return False
    # Remove surrounding whitespace before recognizing legacy messages.
    text = value.strip()
    # List fallback strings returned by earlier retrieval services.
    placeholders = {
        # Recognize a rules search with no matches.
        "no rules found.",
        # Recognize a permits search with no matches.
        "no permits found.",
        # Recognize the legacy network-failure placeholder.
        "service unreachable over network.",
        # Recognize a field populated with the generic unavailable marker.
        "n/a",
        # Finish defining known empty-evidence messages.
    }
    # Reject placeholders case-insensitively and check for prefixed failures.
    return text.casefold() not in placeholders and not text.startswith(
        # Exclude service exception messages from the source excerpts.
        ("RAG error:", "RAG service offline.")
        # Complete the evidence-presence test.
    )


# Reconcile reported RAG outcomes with what came back over HTTP.
# Derive retrieval and report statuses independently so partial results remain visible.
def rag_component_status(rag_data: dict[str, Any], http_ok: bool) -> dict[str, str]:
    # Document support for both explicit MS4 status fields and legacy payloads.
    """Read the new status fields and conservatively support the M3 response."""
    # Count how many legacy evidence categories contain real excerpts.
    evidence_count = sum(
        # Test a single legacy field for usable text.
        evidence_available(rag_data.get(field))
        # Inspect rules and permits as separate evidence categories.
        for field in ("retrieved_rules", "retrieved_permits")
        # Finish counting the available categories.
    )
    # Map zero, one or two categories to a retrieval status.
    retrieval = ("unavailable", "partial", "available")[evidence_count]
    # Read the status reported directly by a newer RAG service.
    declared_retrieval = rag_data.get("retrieval_status")
    # Accept a declared status only if it belongs to the known vocabulary.
    if declared_retrieval in {"available", "partial", "unavailable"}:
        # Give the accepted explicit retrieval status precedence.
        retrieval = declared_retrieval

    # Inspect the report independently of the classifier result.
    report = rag_data.get("report")
    # Assume generation failed until the reply establishes otherwise.
    report_status = "failed"
    # Check that the legacy report is usable before calling it generated.
    if (
        # Require the RAG HTTP request to have succeeded.
        http_ok
        # Exclude payloads carrying an explicit RAG error.
        and not rag_data.get("error")
        # Require some retrieved evidence for the legacy report check.
        and retrieval != "unavailable"
        # Require the returned report to be text.
        and isinstance(report, str)
        # Require actual report content after trimming whitespace.
        and report.strip()
        # Enter classification of a nonempty legacy report.
    ):
        # Recognize the message produced when the classifier could not score.
        if report.startswith("Prediction unavailable."):
            # Mark the generation step as deliberately skipped.
            report_status = "skipped"
        # Screen out legacy service failures that resemble report text.
        elif not report.startswith(("RAG error:", "RAG service offline.")):
            # Mark a usable legacy report as generated.
            report_status = "generated"
    # Read the newer service's explicit generation outcome.
    declared_report = rag_data.get("report_status")
    # Accept only the report states recognized by the API contract.
    if declared_report in {"generated", "skipped", "failed"}:
        # Use the declared generation state when valid.
        report_status = declared_report
    # An HTTP failure cannot be presented as a completed generated report.
    # Guard against a generation success claim on an unsuccessful HTTP response.
    if not http_ok and report_status == "generated":
        # Override that inconsistent success with a failure state.
        report_status = "failed"
    # Expose retrieval and report outcomes as separate fields.
    return {"retrieval": retrieval, "report": report_status}


# Keep the user’s full text while preparing a schema-compatible classifier row.
# Adapt the classifier row only for the verified front-facade vocabulary mismatch.
def classifier_inputs(model_inputs: dict, schema_path: str | None) -> tuple[dict, bool]:
    # Describe why the adapter depends on an explicitly selected schema.
    """Project one known taxonomy/schema mismatch for an explicitly selected model bundle."""
    # Name the exact normalized facade-location token from proposal preparation.
    front = "facade_locations_front_facade"
    # Name the classifier column carrying the work-token list.
    column = "feature_work_tokens"
    # Read the prepared token cell without changing the original row.
    value = model_inputs.get(column)
    # Skip projection when the opt-in schema or text cell is missing.
    if not schema_path or not isinstance(value, str):
        # Return the original features with the omission flag cleared.
        return model_inputs, False
    # Parse the semicolon-separated tokens and discard empty entries.
    tokens = [token.strip() for token in value.split(";") if token.strip()]
    # Check whether this proposal actually carries the unsupported detail.
    if front not in tokens:
        # Preserve rows that do not present the specific facade mismatch.
        return model_inputs, False

    # Load the selected model's serialized feature transformer for comparison.
    schema = ModelFeatureTransformer.from_dict(json.loads(Path(schema_path).read_text()))
    # Verify that the schema version and token column match this adapter.
    if (
        schema.schema_version != "1.0.0"
        or schema.work_token_column != column
        # Leave a trained or accepted facade token available to its model.
        or front in schema.work_tokens
        or front in schema.model_features
    ):
        # Pass through the original model inputs for other schema configurations.
        return model_inputs, False
    # Remove only the unsupported facade token from the candidate token list.
    remaining = [token for token in tokens if token != front]
    # Require at least one remaining token and validate all against the vocabulary.
    if not remaining or set(remaining).difference(schema.work_tokens):
        # Leave ambiguous or otherwise unsupported rows to the normal classifier path.
        return model_inputs, False

    # Copy the row with the projected token cell and flag the omission for the UI.
    return {**model_inputs, column: "; ".join(remaining)}, True


# Accept only a confirmed resolution before starting inference or retrieval.
def resolve_property(address: str) -> PropertyResolution:
    try:
        response = requests.post(
            PROPERTY_RESOLVER_URL,
            json={"address": address},
            headers=service_headers(PROPERTY_RESOLVER_URL),
            timeout=25,
        )
        result = PropertyResolution.model_validate(response.json())
    except (requests.RequestException, GoogleAuthError, ValueError) as exc:
        # Keep dependencies and payload details in server-side diagnostics.
        print(f"Address lookup failed ({type(exc).__name__}).")
    else:
        if response.status_code == 200 and result.status == "resolved" and (result.normalized_address or "").strip():
            return result
        # A bare 404 can mean a misconfigured route. Match the resolver's typed outcome too.
        if response.status_code == 404 and result.status == "not_found":
            raise HTTPException(
                422,
                detail={
                    "code": "address_not_found",
                    "field": "address",
                    "message": "We couldn’t find that NYC address. Check the street number, street name, and borough.",
                },
            )
        if response.status_code == 400 and result.status == "invalid_address":
            raise HTTPException(
                422,
                detail={
                    "code": "invalid_address",
                    "field": "address",
                    "message": "Enter a NYC street number and street name. Include the borough or ZIP code.",
                },
            )
        print(f"Unexpected address lookup result (HTTP {response.status_code}, status {result.status}).")
    # Infrastructure failures are retryable and should never ask the user to correct their address.
    raise HTTPException(
        503,
        detail={
            "code": "address_lookup_unavailable",
            "message": "Address lookup is temporarily unavailable. Please try again.",
        },
    )


# Coordinate resolution, model scoring, retrieval and reporting for one proposal.
def execute_pipeline(address: str, proposed_work: str, operating_mode: str = "BALANCED") -> dict[str, Any]:
    """Execute the full pipeline across the property, prediction and retrieval services."""
    resolved_property = resolve_property(address)

    # Step 2: Run local feature preparation & Vertex AI Endpoint prediction
    # Announce entry into feature preparation and classifier inference.
    print("Preparing proposal and calling Vertex AI Endpoint...")
    # Derive property, lookup and model inputs from the full user proposal.
    proposal = prepare_proposal(address, proposed_work, property_info=resolved_property)
    # Initialize the limitation flag before optional model projection.
    front_facade_omitted = False

    # Isolate scoring failures so the evidence service still gets the original proposal.
    try:
        # Build the model-only feature row and record whether projection was needed.
        model_inputs, front_facade_omitted = classifier_inputs(
            # Pass the prepared inputs and optional verified schema location.
            proposal["model_inputs"],
            os.environ.get("LANDMARKERS_CLASSIFIER_SCHEMA"),
            # Finish preparing the classifier-specific input.
        )
        # Wrap the single proposal row in the batch format expected by Vertex.
        instances = [model_inputs]
        # Acquire the cached endpoint client for inference.
        endpoint = get_vertex_endpoint()
        # Try the normal request before considering a transient retry.
        try:
            # Submit the prepared row to the deployed classifier.
            prediction_response = endpoint.predict(instances=instances)
        # Handle the specific transient service-unavailable exception once.
        except ServiceUnavailable:
            # Explain in the server log why a second prediction call is about to run.
            print("Vertex prediction returned 503; retrying the same model inputs once.")
            # Wait one second before the retry.
            sleep(1)
            # Reuse the same batch with a bounded retry timeout.
            prediction_response = endpoint.predict(instances=instances, timeout=15)
        # Read the first prediction corresponding to this one input row.
        pred_result = prediction_response.predictions[0]
        # Read the classifier's raw commission probability.
        probability = pred_result.get("commission_probability")
        # Read the pathway selected by the classifier.
        pathway = pred_result.get("predicted_pathway")
        # Reject an invalid response before exposing it to RAG or the browser.
        if (
            # Accept numeric scores but exclude boolean values.
            type(probability) not in (int, float)
            # Reject infinite or NaN probability values.
            or not isfinite(probability)
            # Require the probability to be a fraction between zero and one.
            or not 0 <= probability <= 1
            # Require a textual review pathway.
            or not isinstance(pathway, str)
            # Reject an empty pathway label.
            or not pathway.strip()
            # Reject the explicit unknown prediction sentinel.
            or pathway.strip().upper() == "UNKNOWN"
            # Honor any explicit prediction error in the model payload.
            or pred_result.get("error")
            # Reject the model's own failure state.
            or str(pred_result.get("model_status", "")).strip().upper() == "FAILED"
            # Enter the common handling for an unusable score.
        ):
            # Convert invalid model output into a traceable scoring failure.
            raise ValueError("Vertex returned an unusable review-pathway prediction")

        # Assemble the scored prediction passed to the evidence service and the UI.
        prediction = {
            # Preserve the validated probability from Vertex.
            "commission_probability": probability,
            # Preserve the validated pathway label.
            "predicted_pathway": pathway,
            # Pass through the model threshold with the legacy zero default.
            "threshold": pred_result.get("threshold", 0.0),
            # Attach the caller's operating mode label.
            "operating_mode": operating_mode,
            # Identify the online Vertex endpoint as the source of this score.
            "model_status": "VERTEX_AI_ENDPOINT",
            # Finish the successful classifier payload.
        }
    # Capture scoring, schema or response-validation exceptions.
    except Exception as exc:
        # Log the prediction failure for endpoint diagnosis.
        print(f"Vertex AI endpoint prediction failed: {exc}")
        # Build an explicit failure payload that retrieval can still consume.
        prediction = {
            # Record the predictor exception in the failure details.
            "error": str(exc),
            # Flag this proposal as lacking a usable prediction.
            "model_status": "FAILED",
            # Finish the prediction failure payload.
        }

    # Step 3: Call rag_service Cloud Run service securely
    # Start with an empty RAG payload for downstream failure handling.
    rag_data = {}
    # Assume no successful RAG response until one is received.
    rag_http_ok = False

    # Construct the retrieval request from the original work and its prediction.
    rag_payload = {
        # Send the full unprojected work description, including facade detail.
        "query": proposed_work,
        # Group parcel and landmark fields as property context.
        "property_context": {
            # Prefer the resolver's normalized address and fall back to the user entry.
            "address": resolved_property.normalized_address or address,
            # Include the borough when resolution supplied it.
            "borough": resolved_property.borough,
            # Attach the resolved block for parcel matching.
            "block": resolved_property.block,
            # Attach the resolved lot for parcel matching.
            "lot": resolved_property.lot,
            # Include the combined borough-block-lot identifier if available.
            "bbl": resolved_property.bbl,
            # Attach the designation types found during proposal preparation.
            "designation_types": proposal["lookup"].get("designation_types", []),
            # Finish the property context object.
        },
        # Pass the classifier outcome, including any explicit failure, into RAG.
        "prediction": prediction,
        # Finish assembling the downstream query.
    }

    # Isolate RAG service and response errors from the classifier result.
    try:
        # Choose local or authenticated headers for the selected RAG route.
        headers = service_headers(RAG_SERVICE_URL)
        # Send the retrieval and generation request with a 60-second read timeout.
        rag_res = requests.post(RAG_SERVICE_URL, json=rag_payload, headers=headers, timeout=60)
        # Decode the service response for validation.
        response_body = rag_res.json()
        # Check the top-level shape before accessing evidence fields.
        if not isinstance(response_body, dict):
            # Treat non-object JSON as a downstream contract failure.
            raise ValueError("RAG returned a JSON value outside the response contract")
        # Keep the parsed RAG data for building the API response.
        rag_data = response_body
        # Record HTTP success independently of the returned JSON.
        rag_http_ok = rag_res.ok
    # Handle network, JSON and payload-shape failures for this service call.
    except Exception as exc:
        # Log the RAG target and exception so the unavailable stage can be traced.
        print(f"Could not reach rag_service at {RAG_SERVICE_URL}: {exc}")

    # Combine classifier and evidence-stage statuses for this proposal.
    component_status = {
        # Derive prediction availability from the model outcome.
        "prediction": "unavailable" if prediction["model_status"] == "FAILED" else "available",
        # Merge separately evaluated retrieval and report statuses.
        **rag_component_status(rag_data, rag_http_ok),
        # Finish the status object shown by the Research Desk.
    }
    # Start a list of limitations and degraded-stage indicators.
    warnings = []
    # Check whether the model input omitted the facade token.
    if front_facade_omitted:
        # Expose the specific model-vocabulary limitation to the browser.
        warnings.append("FRONT_FACADE_NOT_MODELED")
    # Check for a missing classifier output.
    if component_status["prediction"] == "unavailable":
        # Flag the missing pathway and probability.
        warnings.append("PREDICTION_UNAVAILABLE")
    # Check whether only part of the evidence is available.
    if component_status["retrieval"] == "partial":
        # Tell the UI to label the retrieval result as partial.
        warnings.append("RAG_EVIDENCE_PARTIAL")
    # Check whether both evidence categories are unavailable.
    if component_status["retrieval"] == "unavailable":
        # Flag the absence of usable retrieved evidence.
        warnings.append("RAG_EVIDENCE_UNAVAILABLE")
    # Check whether report generation failed.
    if component_status["report"] == "failed":
        # Expose a report-unavailable warning alongside the other stages.
        warnings.append("REPORT_UNAVAILABLE")
    # Check whether report generation was deliberately bypassed.
    if component_status["report"] == "skipped":
        # Distinguish a skipped report from a failed generation call.
        warnings.append("REPORT_SKIPPED")

    # Build the public analysis response for the Desk gateway.
    return {
        # Include the property data produced during proposal preparation.
        "property": proposal["property"],
        # Include landmark and parcel lookup details.
        "lookup": proposal["lookup"],
        # Include the validated score or its recorded failure.
        "prediction": prediction,
        # Group returned sources and index information for the evidence panel.
        "retrieved_evidence": {
            # Expose rule excerpts from the RAG response.
            "rules": rag_data.get("retrieved_rules"),
            # Expose permit excerpts from the RAG response.
            "permits": rag_data.get("retrieved_permits"),
            # Forward structured matches or supply empty category lists.
            "matches": rag_data.get("matches", {"rule": [], "permit": []}),
            # Attach provenance about the index when RAG supplied it.
            "index": rag_data.get("index"),
            # Finish the evidence object.
        },
        # Suppress report text when the generation status is failed.
        "report": rag_data.get("report") if component_status["report"] != "failed" else None,
        # Return per-component health for this specific analysis.
        "component_status": component_status,
        # Expose accumulated limitations with the response.
        "warnings": warnings,
        # Finish the orchestrator response contract.
    }


# Register the proposal submission route used by the Desk.
@app.post("/analyze")
# Translate a validated request into one multi-service pipeline execution.
def analyze(req: AnalyzeRequest) -> dict[str, Any]:
    # Map otherwise unhandled pipeline failures to an API error.
    try:
        # Pass the address, work description and selected mode through together.
        return execute_pipeline(req.address, req.proposed_work, req.operating_mode)
    except HTTPException:
        # Preserve typed address and lookup errors for the Desk gateway.
        raise
    # Catch an unhandled error outside the stage-specific fallback paths.
    except Exception as exc:
        # Return an HTTP 500 with the underlying message for diagnosis.
        raise HTTPException(status_code=500, detail=str(exc))
