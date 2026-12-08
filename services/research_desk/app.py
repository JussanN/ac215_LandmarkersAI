# Describe the web gateway that serves the proposal and chat windows from one origin.
"""Local same-origin browser companion for Liam's existing M4 orchestrator."""

# Use the standard library for configuration, signed sessions and fixture loading.
# Supply the SHA-256 hash used to sign browser sessions.
import hashlib

# Authenticate the session nonce with the Desk's private signing key.
import hmac

# Decode the recorded proposal fixture at startup.
import json

# Read the Desk mode and upstream URL from the process environment.
import os

# Locate the page assets relative to this Python module.
from pathlib import Path

# Generate independent session identifiers and signing keys.
import secrets
from urllib.parse import urlsplit

# Restrict the API's answer-mode field to a fixed set of strings.
from typing import Literal

# Load the FastAPI transport and request-model dependencies.
# Send the live proposal to the orchestrator asynchronously.
import httpx

# Define HTTP routes, inspect incoming requests and return typed HTTP failures.
from fastapi import FastAPI, HTTPException, Request

# Stream the UI's existing HTML files through FastAPI.
from fastapi.responses import FileResponse

# Serve JavaScript and styles from the same origin as the result API.
from fastapi.staticfiles import StaticFiles

# Define input validation rules shared by proposal and chat requests.
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

# Connect Desk routes to saved result storage, evidence comparisons and review.
# Import the model-review and historical-comparison paths.
from . import council, precedents

# Build a normalized analysis and retain it under the owning session.
from .context import ResultStore, make_snapshot

# Recover supported answers from saved evidence after a live review failure.
from .grounded_fallback import apply_fallback

# Initialize service configuration, process-local state and browser assets.
# Resolve resources consistently regardless of the directory used to start the server.
HERE = Path(__file__).resolve().parent
# Load the bundled 17 King request and its recorded response once.
SAMPLE = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
# Default to offline demonstration mode and normalize the configured spelling.
MODE = os.environ.get("DESK_MODE", "demo").lower()
# Check startup configuration before exposing any route.
if MODE not in {"demo", "live"}:
    # Abort startup if the Desk cannot tell whether it should call the live service.
    raise ValueError("DESK_MODE must be demo or live")
# Select the configured orchestrator, with the local WSL port as default.
ANALYZE_URL = os.environ.get("DESK_ANALYZE_URL", "http://127.0.0.1:18080/analyze")
if os.environ.get("LANDMARKERS_DEPLOYMENT") == "kubernetes":
    if MODE != "live" or not (os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("DESK_PROJECT")):
        raise ValueError("Kubernetes Research Desk requires live mode and a Google Cloud project")
    target = urlsplit(os.environ.get("DESK_ANALYZE_URL", ""))
    host = target.hostname or ""
    cluster_host = bool(host) and (("." not in host and host != "localhost") or host.endswith(".svc.cluster.local"))
    if target.scheme != "http" or not cluster_host or target.path != "/analyze":
        raise ValueError("Kubernetes deployment requires an internal DESK_ANALYZE_URL ending in /analyze")
# Prefix the per-port browser cookie with the application's name.
COOKIE = "landmarkers_desk_session"
# The GKE Gateway terminates TLS before forwarding HTTP to this pod.
PUBLIC_HTTPS = os.environ.get("DESK_PUBLIC_HTTPS") == "1"
# Create a fresh key for this process. Restarting the Desk invalidates its old signatures.
SESSION_SECRET = secrets.token_bytes(32)
# Keep recent analyses and chat turns in this Desk process.
store = ResultStore()
# Create the application object served by Uvicorn.
app = FastAPI(title="LandmarkersAI Research Desk")
# Map browser asset URLs to the service's UI directory.
app.mount("/assets", StaticFiles(directory=HERE / "ui"), name="assets")


# Define the input contract inherited by both POST request bodies.
class StrictInput(BaseModel):
    # Reject undeclared fields and trim whitespace before validating input.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# Accept the two values that identify the proposal to analyze.
class Proposal(StrictInput):
    # Require an address with at least one and at most 320 characters.
    address: str = Field(min_length=1, max_length=320)
    # Bound the work description at 4,000 characters.
    proposed_work: str = Field(min_length=1, max_length=4000)

    @field_validator("address", "proposed_work", mode="before")
    @classmethod
    def reject_blank_fields(cls, value, info: ValidationInfo):
        """Give API clients the same correction they would see beside a blank form field."""
        if isinstance(value, str) and not value.strip():
            message = (
                "Enter a New York City street address."
                if info.field_name == "address"
                else "Describe the work you are proposing."
            )
            raise PydanticCustomError("string_too_short", message, {"min_length": 1})
        return value


# Describe the question, its saved result and its optional conversation branch.
class Question(StrictInput):
    # Require the server-issued ID for the specific proposal being discussed.
    analysis_id: str = Field(min_length=1, max_length=120)
    # Bound an individual question at 1,500 characters.
    question: str = Field(min_length=1, max_length=1500)
    # Select one review path. Ordinary questions default to a single quick review.
    mode: Literal["quick", "council"] = "quick"
    # Link a follow-up to a prior turn when the browser supplies its ID.
    previous_turn_id: str | None = Field(default=None, min_length=1, max_length=120)


# Sign an opaque session nonce so the gateway can recognize a returning browser.
def signed_session(nonce):
    # Compute the nonce's SHA-256 HMAC using this process's key.
    signature = hmac.new(SESSION_SECRET, nonce.encode("ascii"), hashlib.sha256).hexdigest()
    # Join nonce and signature in the format checked by the middleware.
    return nonce + "." + signature


# Register session handling around every HTTP route.
@app.middleware("http")
# Resolve the current request's owner and establish a cookie only on bootstrap routes.
async def session_cookie(request: Request, call_next):
    # Authenticate the session attached to this specific Desk port.
    # Browsers share host cookies across ports. Each local Desk owns its own result store.
    # Use the externally visible port, including conventional defaults for HTTP and HTTPS.
    port = request.url.port or (443 if request.url.scheme == "https" or PUBLIC_HTTPS else 80)
    # Give the live and demo instances different cookie names on the same host.
    cookie_name = f"{COOKIE}_{port}"
    # Read this port's cookie or use an empty token for a first visit.
    token = request.cookies.get(cookie_name, "")
    # Extract the nonce from the signed value.
    nonce = token.split(".", 1)[0]
    # Check the nonce length and character set before computing its signature.
    valid = (
        len(nonce) == 32
        and token.isascii()
        # Compare the complete expected token using a timing-resistant comparison.
        and secrets.compare_digest(token, signed_session(nonce))
    )
    # Handle an absent or invalid credential as a fresh session.
    if not valid:
        # Generate 16 bytes of random session identity encoded as 32 hexadecimal characters.
        nonce = secrets.token_hex(16)
    # Make the owner available to analysis and chat handlers for this request.
    request.state.owner = nonce
    # Expose whether this request brought back an already valid cookie.
    request.state.session_ready = valid
    # Apply browser privacy controls and limit cookie creation to successful bootstrap responses.
    # Execute the route with its resolved session state.
    response = await call_next(request)
    # Prevent a cache from replaying another or expired analysis page.
    response.headers["Cache-Control"] = "no-store"
    # Suppress referrer details on links from Research Desk pages.
    response.headers["Referrer-Policy"] = "no-referrer"
    # An asset, popup navigation or failed lookup must not replace the proposal's owner.
    # Identify the requests that may bootstrap a new browser session.
    establishes_session = (request.method, request.url.path) in {
        # Allow either the settings handshake or a direct successful analysis.
        ("GET", "/api/config"),
        ("POST", "/api/analyze"),
        # Finish defining the two allowed method-and-path pairs.
    }
    # Issue a cookie only after a successful bootstrap for an unrecognized session.
    if not valid and establishes_session and response.status_code == 200:
        # Sign the nonce and limit client-script access and cross-site cookie transmission.
        response.set_cookie(
            cookie_name,
            signed_session(nonce),
            httponly=True,
            samesite="strict",
            # Set the Secure flag for HTTPS and make the cookie available throughout the Desk.
            secure=request.url.scheme == "https" or PUBLIC_HTTPS,
            path="/",
        )
    # Return the handler response with these session and cache controls.
    return response


# Expose the main page while keeping its static HTML route out of the API schema.
@app.get("/", include_in_schema=False)
# Serve the form for submitting an address and proposed work.
async def main_window():
    # Send the proposal page stored with the service's assets.
    return FileResponse(HERE / "ui" / "index.html")


# Expose the separate chat window on the same browser origin.
@app.get("/chat-window", include_in_schema=False)
# Serve the chat shell that requests its saved proposal from the gateway.
async def chat_window():
    # Deliver the HTML used for both the popup and the embedded chat drawer.
    return FileResponse(HERE / "ui" / "chat.html")


# Register the historical case page outside the generated API schema.
@app.get("/precedent-example", include_in_schema=False)
# Serve the historical precedent walkthrough.
async def precedent_example():
    # Return the page for exploring the archived example.
    return FileResponse(HERE / "ui" / "precedent-example.html")


# The gallery is independent of the visitor's session and the live model services.
@app.get("/api/examples")
async def historical_examples():
    return precedents.historical_examples()


# Preserve the existing data endpoint for callers requesting Walton alone.
@app.get("/api/examples/walton")
# Supply the historical example independently of any live proposal.
async def historical_comparison():
    # Build the response from the historical record bundled with the Desk.
    return precedents.historical_example()


@app.get("/livez")
async def livez():
    return {"status": "ok", "service": "research-desk"}


@app.get("/readyz")
async def readyz():
    return {"status": "ok", "service": "research-desk"}


# Register the configuration endpoint used during the browser's session handshake.
@app.get("/api/config")
# Return the settings required to enable the form and its available review modes.
async def config(request: Request):
    # Share the run mode and whether the incoming cookie verified.
    return {
        "mode": MODE,
        "session_ready": request.state.session_ready,
        # Enable the council for offline replay or a fully configured live environment.
        "council_available": MODE == "demo" or council.council_configured(),
        # Seed the initial address from the same sample that drives demo mode.
        "default_address": SAMPLE["request"]["address"],
        # Seed the work field from the matching sample proposal.
        "default_work": SAMPLE["request"]["proposed_work"],
    }


# Only these orchestrator statuses and codes can describe a user-correctable address or lookup outage.
_ADDRESS_MESSAGES = {
    (422, "invalid_address"): "Enter a New York City street address with a building number, street name, and borough.",
    (
        422,
        "address_not_found",
    ): "We couldn’t find this NYC address. Check the building number, street name, and borough.",
    (503, "address_lookup_unavailable"): "Address lookup is temporarily unavailable. Please try again.",
}


def check_analysis_status(reply):
    """Forward known resolver outcomes using Desk-owned copy. Other failures use the generic gateway response."""
    if reply.status_code in (422, 503):
        body = reply.json()
        detail = body.get("detail") if isinstance(body, dict) else None
        code = detail.get("code") if isinstance(detail, dict) else None
        message = _ADDRESS_MESSAGES.get((reply.status_code, code)) if isinstance(code, str) else None
        if message:
            public_detail = {"code": code, "message": message}
            if reply.status_code == 422:
                public_detail["field"] = "address"
            raise HTTPException(reply.status_code, detail=public_detail)
    reply.raise_for_status()


# Forward a validated live proposal and translate upstream failures into HTTP responses.
async def fetch_analysis(proposal):
    # Enclose the network request and JSON parsing in the gateway's error handling.
    try:
        # Extract the host that will receive the analysis request.
        host = httpx.URL(ANALYZE_URL).host
        # Skip environment proxy settings for loopback connections.
        use_env = host not in {"127.0.0.1", "::1", "localhost"}
        # Bound the connection and overall HTTP operations while releasing the client on exit.
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=5), trust_env=use_env) as client:
            # POST only the fields accepted by the proposal model.
            reply = await client.post(ANALYZE_URL, json=proposal.model_dump())
            # Surface an unsuccessful orchestrator status before parsing the response.
            check_analysis_status(reply)
            # Read the orchestrator's JSON response into Python.
            body = reply.json()
    # Recognize a timeout separately from other upstream failures.
    except httpx.TimeoutException:
        # Report a gateway timeout and direct the operator to the orchestrator.
        raise HTTPException(504, "Analysis timed out. Check the orchestrator and retry.") from None
    # Catch transport failures, HTTP error responses and invalid JSON.
    except (httpx.HTTPError, ValueError):
        # Return a generic upstream failure without exposing the raw exception to the browser.
        raise HTTPException(502, "Analysis service failed. Check the existing orchestrator and its logs.") from None
    # Require an object containing a prediction object before building a saved result.
    if not isinstance(body, dict) or not isinstance(body.get("prediction"), dict):
        # Report an unrecognized orchestrator response as a bad gateway result.
        raise HTTPException(502, "Analysis service returned an unrecognized response.")
    # Hand the checked response to the analysis snapshot builder.
    return body


# Register the browser's proposal submission endpoint.
@app.post("/api/analyze")
# Produce and save one analysis tied to this browser session.
async def analyze(proposal: Proposal, request: Request):
    # Choose the real orchestrator or the exact bundled replay before creating the shared snapshot.
    # Use the bundled recording when the service runs offline.
    if MODE == "demo":
        # Compare both incoming fields against the saved case before replaying it.
        if any(getattr(proposal, field) != SAMPLE["request"][field] for field in ("address", "proposed_work")):
            # Explain why changing an input requires live mode.
            raise HTTPException(
                422, "Saved demo covers the displayed 17 King Street proposal. Restore its inputs or start live mode."
            )
        # Load the response associated with that exact sample request.
        body = SAMPLE["response"]
    # Run the live path for an independently submitted proposal.
    else:
        # Await the configured orchestrator's prediction and supporting evidence.
        body = await fetch_analysis(proposal)
    # Preserve this input and the normalized upstream output together.
    snapshot = make_snapshot(proposal.address, proposal.proposed_work, body)
    # Attach the saved result’s own retrieved permit cards.
    snapshot["comparison"] = precedents.build_comparison(snapshot)
    # Store the snapshot under its owner and return a copy including the analysis ID.
    return store.save(request.state.owner, snapshot)


# Enforce ownership and lifetime before any caller uses a result.
def own_result(request, analysis_id):
    # Look up the requested result with the owner established by middleware.
    snapshot = store.load(request.state.owner, analysis_id)
    # Handle missing, expired or differently owned analyses uniformly.
    if snapshot is None:
        # Tell the browser to start a fresh analysis without revealing another session's results.
        raise HTTPException(404, "Result is unavailable in this session or expired. Run the analysis again.")
    # Return the current session's saved snapshot.
    return snapshot


# Expose an owner-scoped lookup for the chat window and live test page.
@app.get("/api/results/{analysis_id}")
# Read a specific saved proposal through its URL identifier.
async def result(analysis_id: str, request: Request):
    # Reuse the same authorization and expiry checks as chat.
    return own_result(request, analysis_id)


# Register the endpoint that answers a question about an existing result.
@app.post("/api/chat")
# Answer from the linked proposal and retain usable replies for follow-up.
async def chat(question: Question, request: Request):
    # Establish the proposal and conversation branch used by all answer paths.
    # Take the owner from verified server-side request state.
    owner = request.state.owner
    # Load this result before asking any model or accepting prior turns.
    snapshot = own_result(request, question.analysis_id)
    # Begin a standalone question with an empty conversation.
    history = ()
    # Load context only when the request names a prior turn.
    if question.previous_turn_id is not None:
        # Resolve the specified turn inside this owner's analysis.
        history = store.turn_history(owner, question.analysis_id, question.previous_turn_id)
        # Handle an unknown or expired parent turn.
        if history is None:
            # Invite a fresh question if the conversation branch cannot be resumed.
            raise HTTPException(404, "Previous reply is unavailable for this analysis. Start a new question.")
    # Previous replies clarify references in follow-ups. The saved evidence remains the authority.
    # Give the reviewer the original snapshot plus bounded prior question-and-answer pairs.
    context = {**snapshot, "history": [{"question": q, "answer": a} for q, a in history]}
    # Choose a deterministic precedent answer first, then the selected live or demo review.
    # Try deterministic precedent answers that reuse the comparison already on screen.
    reply = precedents.comparison_reply(snapshot, question.question)
    # Send remaining questions through the review path selected by the user.
    if reply is None:
        # Translate unexpected review failures at the HTTP boundary.
        try:
            # Request a quick or council answer in the active live or demo mode.
            reply = await council.answer_question(context, question.question, question.mode, MODE == "demo")
        # Catch unexpected review errors before they reach the browser.
        except Exception:
            # Return a temporary chat failure while preserving the saved proposal.
            raise HTTPException(
                503, "The research assistant is unavailable. Your saved analysis is still available."
            ) from None
        # Apply saved-evidence recovery only to live review results.
        if MODE == "live":
            # Replace unusable review content with grounded material when available.
            reply = apply_fallback(context, question.question, reply)
    # Record eligible replies only while their parent proposal is still available.
    # Start with no follow-up handle for this reply.
    turn_id = None
    # Allow a completed answer or a documented lack of context to start a new turn.
    can_continue = reply.get("status") in ("answered", "insufficient_context") or (
        # Also permit a cited answer recovered from saved evidence or a partial review.
        reply.get("answer_origin") in ("saved_analysis", "partial_review")
        and bool(reply.get("citations"))
        # Finish the criteria for retaining this conversation branch.
    )
    # Save only replies with an eligible status and text answer.
    if can_continue and isinstance(reply.get("answer"), str):
        # Record the question and reply alongside their preceding history.
        turn_id = store.record_turn(owner, question.analysis_id, history, question.question, reply["answer"])
        # Notice if the linked proposal has expired during review.
        if turn_id is None:
            # Report that expiry rather than publishing a dead follow-up ID.
            raise HTTPException(404, "Result expired during review. Run the analysis again.")
    # Return the answer and explicit identifiers for this proposal and its next turn.
    return {**reply, "analysis_id": question.analysis_id, "turn_id": turn_id}
