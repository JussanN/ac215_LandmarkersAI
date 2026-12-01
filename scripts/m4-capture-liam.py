#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Explain that degraded component outcomes are retained as evidence.
"""Record a real /analyze run, including a useful result when a dependency fails."""

# Parse CLI options and generate usage text for this check.
import argparse

# Record run timestamps in UTC so they can be matched with provider logs.
from datetime import datetime, timezone

# Encode and decode the structured request, model or evidence payloads used below.
import json

# Read a bearer token from the caller-selected environment variable when requested.
import os

# Resolve artifact and service paths with filesystem-aware operations.
from pathlib import Path

# Record Git revision and tracked edits as provenance for this analysis capture.
import subprocess

# Write diagnostics and expose the outcome as a shell exit status.
import sys

# Distinguish HTTP or connection failures from valid service replies.
from urllib.error import HTTPError, URLError

# Validate the remote or loopback orchestrator base URL before sending a token.
from urllib.parse import urlsplit

# Send the documented GET and JSON POST requests to the selected orchestrator.
from urllib.request import Request, urlopen


# Make a JSON request and preserve its HTTP status and body even for an error response.
def request_json(url, payload, token):
    # Request an API response in JSON form.
    headers = {"Accept": "application/json"}
    # Check for an optional short-lived access token.
    if token:
        # Send the token to the selected endpoint as a bearer credential.
        headers["Authorization"] = f"Bearer {token}"
    # Leave the request body empty for a GET probe.
    body = None
    # A payload switches this call to a JSON submission.
    if payload is not None:
        # Declare the encoding contract for the outgoing proposal.
        headers["Content-Type"] = "application/json"
        # Serialize the request object into UTF-8 bytes.
        body = json.dumps(payload).encode("utf-8")
    # Build an HTTP request with the selected method and headers.
    request = Request(url, data=body, headers=headers)
    # Open the request while retaining HTTP error responses for inspection.
    try:
        # Wait up to 150 seconds for the service to return.
        response = urlopen(request, timeout=150)
    # Capture HTTP error responses as readable response objects.
    except HTTPError as error:
        # Use the failure response's status and body in the evidence record.
        response = error
    # Close the response after consuming it.
    with response:
        # Read the complete downstream response.
        content = response.read()
        # Attempt to interpret the payload as JSON.
        try:
            # Decode the API's structured response.
            decoded = json.loads(content)
        # Handle error pages or other malformed JSON responses.
        except (UnicodeError, ValueError):
            # Record non-JSON response text with an explicit format diagnostic.
            decoded = {"error": "NON_JSON_RESPONSE", "body": content.decode("utf-8", errors="replace")}
        # Return both transport status and content to the capture writer.
        return response.status, decoded


# Persist one named evidence document in the current capture directory.
def write_json(directory, name, value):
    # Write indented UTF-8 JSON with a trailing newline for review in Git.
    (directory / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# Retain the original HTTP evidence and independently determine which stages succeeded.
# Capture a real proposal, then assess prediction, retrieval and report independently.
def main():
    # Create the capture CLI using the module's description.
    parser = argparse.ArgumentParser(description=__doc__)
    # Select the analysis service to probe.
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    # Accept a JSON file describing the proposal to analyze.
    parser.add_argument(
        "--request",
        type=Path,
        # Default to the documented MS4 sample request.
        default=Path("docs/milestone4/examples/analyze-request.json"),
    )
    # Require an explicit destination for this run's evidence.
    parser.add_argument("--output-dir", type=Path, required=True)
    # Accept the name of an environment variable holding an optional token.
    parser.add_argument("--token-env", help="Environment variable containing a short-lived bearer token")
    # Allow degraded outcomes only when the caller explicitly requests it.
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        # Describe the partial-state evidence option for the command-line help.
        help="Accept documented partial states when collecting failure-case evidence",
    )
    # Read the selected capture settings.
    args = parser.parse_args()
    # Split the target URL for structural checks.
    parts = urlsplit(args.base_url)
    # Require HTTP(S) and reject ambiguous service targets or embedded credentials.
    if (
        parts.scheme not in {"http", "https"}
        or not parts.netloc
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        # Explain the required endpoint URL format.
        parser.error("base-url must be an HTTP(S) service URL without credentials, query, or fragment")
    # Read only the selected environment variable for optional authentication.
    token = os.environ.get(args.token_env, "") if args.token_env else ""
    # Check whether the caller selected an empty token variable.
    if args.token_env and not token:
        # Stop before submitting an accidentally unauthenticated capture.
        parser.error("The selected token environment variable is empty")
    # Read the original JSON proposal supplied for this run.
    payload = json.loads(args.request.read_text(encoding="utf-8"))
    # Ensure the request identifies both a property and the proposed work.
    if not isinstance(payload, dict) or not payload.get("address") or not payload.get("proposed_work"):
        # Reject an incomplete proposal before consuming model resources.
        parser.error("request must contain address and proposed_work")
    # Detect evidence that would otherwise be overwritten.
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        # Request a fresh output directory to keep earlier captures intact.
        parser.error("Use a new output directory so earlier evidence stays identifiable")
    # Create the capture directory and any required parent directories.
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # Archive the exact submitted proposal before the network calls.
    write_json(args.output_dir, "request.json", payload)
    # Assemble provenance and acceptance fields for this run.
    summary = {
        # Record the time in UTC for comparison with service logs.
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        # Store the normalized analysis-service base URL.
        "base_url": args.base_url.rstrip("/"),
        # Mark this record as evidence from a real HTTP exchange.
        "evidence_kind": "live_http_capture",
        # Default to unaccepted until the stage checks complete.
        "accepted": False,
        # Finish initializing capture metadata.
    }
    # Ask Git which revision produced this run.
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    # Store the commit if the checkout can identify it.
    summary["git_commit"] = revision.stdout.strip() if revision.returncode == 0 else None
    # Inspect tracked modifications that might change behavior since that commit.
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        # Capture the Git diagnostic without failing an otherwise valid run.
        capture_output=True,
        text=True,
        check=False,
    )
    # Record whether the run used an edited tracked tree when detectable.
    summary["tracked_changes_present"] = bool(dirty.stdout.strip()) if dirty.returncode == 0 else None
    # Capture health and analysis outcomes together while preserving any failure.
    try:
        # Fetch the orchestrator's readiness response.
        status, body = request_json(summary["base_url"] + "/health", None, token)
        # Record the health route's HTTP status separately.
        summary["health_http_status"] = status
        # Save the full health payload alongside the proposal.
        write_json(args.output_dir, "health.json", body)
        # Require a successful health status and explicit ready response.
        health_ok = status == 200 and isinstance(body, dict) and body.get("status") == "ok"
        # Send this proposal for actual analysis and await the response.
        status, body = request_json(summary["base_url"] + "/analyze", payload, token)
        # Record the analysis route's HTTP status separately.
        summary["analyze_http_status"] = status
        # Save the full result even if a downstream stage degraded.
        write_json(args.output_dir, "response.json", body)
        # Extract per-stage statuses from an object-shaped response.
        states = body.get("component_status", {}) if isinstance(body, dict) else {}
        # Detect an invalid component-status structure.
        if not isinstance(states, dict):
            # Treat malformed status metadata as missing.
            states = {}
        # Expose the component outcomes in the short run summary.
        summary["component_status"] = states
        # Retain the application's explicit warnings when present.
        summary["warnings"] = body.get("warnings", []) if isinstance(body, dict) else []
        # Check each stage against the documented status vocabulary.
        valid_states = (
            # Require an object containing the component statuses.
            isinstance(states, dict)
            # Validate the prediction availability state.
            and states.get("prediction") in {"available", "unavailable"}
            # Accept complete, partial or unavailable retrieval as recognized states.
            and states.get("retrieval") in {"available", "partial", "unavailable"}
            # Validate generated, skipped or failed report handling.
            and states.get("report") in {"generated", "skipped", "failed"}
            # Finish checking the shape of the component-status contract.
        )
        # Detect the fully successful combination for a complete-flow capture.
        complete = states == {"prediction": "available", "retrieval": "available", "report": "generated"}
        # Read report text only from object-shaped responses.
        report = body.get("report") if isinstance(body, dict) else None
        # Require nonempty text when the service claims a generated report.
        valid_report = states.get("report") != "generated" or (isinstance(report, str) and bool(report.strip()))
        # Combine transport success, contract validity and the requested completeness policy.
        summary["accepted"] = (
            health_ok and status == 200 and valid_states and valid_report and (complete or args.allow_partial)
        )
        # Detect an incompatible API response before reporting a component failure.
        if not valid_states:
            # Describe a missing or invalid stage contract in the summary.
            summary["failure"] = "Response does not contain the M4 component status contract"
        # Distinguish a valid degraded response from a fully accepted run.
        elif not summary["accepted"]:
            # Direct the reviewer to the captured response and logs.
            summary["failure"] = "The complete live flow did not pass. Inspect response.json and service logs."
    # Catch transport, filesystem and response-decoding failures.
    except (URLError, OSError, ValueError, TimeoutError) as error:
        # Keep both the exception type and its message with the run.
        summary["failure"] = f"{type(error).__name__}: {error}"
    # Persist the final acceptance outcome even for degraded results.
    write_json(args.output_dir, "summary.json", summary)
    # Print the reviewable metadata in the terminal.
    print(json.dumps(summary, indent=2))
    # Return success only when the requested capture policy passed.
    return 0 if summary["accepted"] else 1


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Return the workflow’s final status code to the invoking shell.
    sys.exit(main())
