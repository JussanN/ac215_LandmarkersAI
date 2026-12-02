#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Describe this live retrieval/report check with a previously captured prediction.
"""Capture real RAG readiness, retrieval, and report generation with a saved M3 prediction."""

# Parse CLI options and generate usage text for this check.
import argparse

# Record run timestamps in UTC so they can be matched with provider logs.
from datetime import datetime, timezone

# Load the shared capture helper from its file path.
import importlib.util

# Encode and decode the structured request, model or evidence payloads used below.
import json

# Resolve artifact and service paths with filesystem-aware operations.
from pathlib import Path

# Record Git revision and tracked edits alongside the saved RAG evidence.
import subprocess

# Publish the capture result to the calling shell as an exit status.
import sys

# Distinguish HTTP or connection failures from valid service replies.
from urllib.error import URLError

# Validate the host and route of the RAG service before submitting evidence.
from urllib.parse import urlsplit


# Reuse the stored King Street prediction to isolate retrieval and report generation.
# Exercise the real RAG component while holding its classifier input fixed.
def main():
    # Set up the capture CLI and describe its use.
    parser = argparse.ArgumentParser(description=__doc__)
    # Target the local RAG service by default.
    parser.add_argument("--base-url", default="http://127.0.0.1:18001")
    # Require a separate output directory for each run.
    parser.add_argument("--output-dir", type=Path, required=True)
    # Read the selected service URL and evidence path.
    args = parser.parse_args()
    # Inspect the URL before using it to send captured data.
    url = urlsplit(args.base_url)
    # Reject URLs with ambiguous targets or embedded credentials.
    if (
        url.scheme not in {"http", "https"}
        or not url.netloc
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        # Explain the accepted service URL shape.
        parser.error("Use an HTTP(S) service URL without credentials, query, or fragment")
    # Resolve the repository root from this script's location.
    repo = Path(__file__).resolve().parents[1]
    # Locate the shared JSON capture helper despite the hyphenated filename.
    spec = importlib.util.spec_from_file_location("m4_capture", repo / "scripts/m4-capture-liam.py")
    # Create an importable module object for that helper.
    capture = importlib.util.module_from_spec(spec)
    # Load the helper's request and JSON-writing functions.
    spec.loader.exec_module(capture)
    # Detect existing files before creating new evidence.
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        # Preserve earlier captures by refusing a nonempty destination.
        parser.error("Use a new output directory for each capture")
    # Create the destination directory and its parents.
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # Locate the original MS3 evidence for the King Street control.
    historical = repo / "docs/evidence/milestone3/orchestrator-17-king"
    # Read the preserved work description.
    original_request = json.loads((historical / "request.json").read_text())
    # Read the reference property, designation and prediction data.
    saved_response = json.loads((historical / "response.json").read_text())
    # Assemble the input that the real RAG route expects.
    request = {
        # Use the originally submitted work description as the retrieval query.
        "query": original_request["proposed_work"],
        # Combine saved property details with the resolved designation types.
        "property_context": {
            **saved_response["property"],
            "designation_types": saved_response["lookup"]["designation_types"],
        },
        # Supply the saved classifier result to the reporting stage.
        "prediction": saved_response["prediction"],
        # Finish the fixed-input RAG request.
    }
    # Archive the exact payload for reproducibility.
    capture.write_json(args.output_dir, "request.json", request)
    # Initialize the capture metadata and acceptance outcome.
    summary = {
        # Timestamp the evidence in UTC.
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        # Label this as a live RAG run using an earlier classifier output.
        "evidence_kind": "live_rag_with_saved_m3_prediction",
        # Identify the exact repository file supplying the prediction.
        "prediction_source": "docs/evidence/milestone3/orchestrator-17-king/response.json",
        # Save the normalized base URL used for all three RAG calls.
        "base_url": args.base_url.rstrip("/"),
        # Require explicit success from all three checks.
        "accepted": False,
        # Finish initializing the run summary.
    }
    # Ask Git which revision is under test.
    revision = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    # Record revision provenance when it can be determined.
    summary["git_commit"] = revision.stdout.strip() if revision.returncode == 0 else None
    # Inspect changes to tracked source files relative to that revision.
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
        # Capture the Git inspection status without aborting the network checks.
        capture_output=True,
        text=True,
        check=False,
    )
    # Record whether tracked edits were present, if Git answered.
    summary["tracked_changes_present"] = bool(status.stdout.strip()) if status.returncode == 0 else None
    # Keep a useful summary even if a later check fails.
    try:
        # Probe the RAG health route without sending a proposal.
        health_status, health = capture.request_json(summary["base_url"] + "/health", None, "")
        # Save the health response, including its index diagnostics.
        capture.write_json(args.output_dir, "health.json", health)
        # Submit the fixed payload to the retrieval-only route.
        retrieve_status, retrieved = capture.request_json(summary["base_url"] + "/retrieve", request, "")
        # Save retrieved excerpts and source metadata for inspection.
        capture.write_json(args.output_dir, "retrieval.json", retrieved)
        # Submit that same payload to the report-generating route.
        query_status, report = capture.request_json(summary["base_url"] + "/query", request, "")
        # Save the RAG report response separately from the retrieval-only output.
        capture.write_json(args.output_dir, "response.json", report)
        # Record the HTTP outcome of each stage.
        summary["http_status"] = {"health": health_status, "retrieve": retrieve_status, "query": query_status}
        # Extract structured rule and permit matches from the retrieval reply.
        matches = retrieved.get("matches", {})
        # Require HTTP success, healthy status and a nonempty index.
        health_ok = health_status == 200 and health.get("status") == "ok" and health.get("count", 0) > 0
        # Require both evidence types and explicit confirmation that retrieval skipped generation.
        retrieval_ok = (
            retrieve_status == 200
            and retrieved.get("generation_performed") is False
            and bool(matches.get("rule"))
            and bool(matches.get("permit"))
        )
        # Require successful generation and actual nonempty report text.
        report_ok = (
            query_status == 200
            and report.get("report_status") == "generated"
            and report.get("generation_performed") is True
            and bool(report.get("report", "").strip())
        )
        # Accept the run only when readiness, retrieval and generation all passed.
        summary["accepted"] = health_ok and retrieval_ok and report_ok
        # Record the index provenance returned by retrieval.
        summary["index"] = retrieved.get("index")
        # Record the generation stage's own status label.
        summary["report_status"] = report.get("report_status")
        # Flag any run that missed at least one of the three checks.
        if not summary["accepted"]:
            # Tell the reviewer which artifacts and logs to inspect.
            summary["failure"] = "Inspect captured responses and RAG container logs for the failed stage"
    # Handle malformed responses, networking and filesystem errors together.
    except (URLError, OSError, ValueError, TimeoutError, AttributeError, TypeError) as error:
        # Preserve the exception type and diagnostic in the capture metadata.
        summary["failure"] = f"{type(error).__name__}: {error}"
    # Save the acceptance result even for unsuccessful runs.
    capture.write_json(args.output_dir, "summary.json", summary)
    # Print the concise run summary for the handoff.
    print(json.dumps(summary, indent=2))
    # Use the capture result as the command's exit status.
    return 0 if summary["accepted"] else 1


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Return the workflow’s final status code to the invoking shell.
    sys.exit(main())
