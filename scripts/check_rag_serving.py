"""Check local RAG readiness and optionally make one real Gemini-backed request."""  # This checks the RAG service directly, not the orchestrator or Cloud Run.  # noqa: E501

import argparse  # Read the local endpoint, restore receipt, and output directory.
from datetime import datetime, timezone  # Record when this check actually ran.
import hashlib  # Record the code bytes used for this serving increment.
import json  # Read the restore identity and write small evidence records.
from pathlib import Path  # Resolve repository files and the evidence output directory.
import subprocess  # Record Git identity without printing environment settings or credentials.
import time  # Allow a short bounded startup wait before checking the service.
from urllib.error import HTTPError, URLError  # Distinguish HTTP failures from connection failures.
from urllib.request import Request, urlopen  # Exercise the actual local HTTP interface using the standard library.


# Keep the diagnostic and evidence records readable.
def write_json(path, value):  # Keep the diagnostic and evidence records readable.
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )  # Write one exact JSON record.


# Send a GET or one POST and retain the actual HTTP status.
def request_json(url, payload=None, timeout=5):  # Send a GET or one POST and retain the actual HTTP status.
    data = None if payload is None else json.dumps(payload).encode("utf-8")  # Encode only a supplied POST body.
    request = Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )  # Keep requests free of credential headers in the local test.
    # Keep the operation inside this boundary so its failure takes the handler below.
    try:  # Read a normal response and a provider-error response through the same path.
        response = urlopen(request, timeout=timeout)  # Use the caller's bounded request timeout.
    except HTTPError as exc:  # Keep the response body even when the server reports a failure.
        response = exc  # HTTPError exposes the status and response stream.
    # Scope resource cleanup to response.
    with response:  # Close the socket after reading the response.
        return response.status, json.loads(response.read())  # Return the actual status and JSON body.


# Run one traceable local serving check.
def main():  # Run one traceable local serving check.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain the scope before a real model request.
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:18001"
    )  # Use the loopback port published by the runbook.
    parser.add_argument(
        "--restore-receipt", type=Path, required=True
    )  # Read expected identity from the independently restored artifact.
    parser.add_argument(
        "--output-dir", type=Path, required=True
    )  # Keep operational evidence in the caller's ignored runtime directory.
    parser.add_argument(
        "--generate", action="store_true", help="Make one real Gemini-backed POST after readiness passes"
    )  # Make the billable generation step explicit.
    args = parser.parse_args()  # Parse the selected endpoint and test scope.
    args.output_dir.mkdir(parents=True, exist_ok=True)  # Prepare a place for successful or failed observations.
    receipt = json.loads(
        args.restore_receipt.read_text(encoding="utf-8")
    )  # Read the verified consumer artifact identity.
    expected = {
        "data_version": receipt["data_version"],
        "index_build_id": receipt["index_build_id"],
        "count": receipt["expected_counts"]["total"],
    }  # Use the receipt rather than hard-coded counts.
    repository = Path(__file__).resolve().parents[1]  # Locate this script's repository checkout.
    code_paths = [
        "services/rag_service/src/app.py",
        "services/rag_service/src/vector_db.py",
        "services/rag_service/src/rag_restore.py",
        "scripts/check_rag_serving.py",
    ]  # Record the exact serving and checking code used.
    record = {
        "status": "STARTED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "artifact": receipt,
        "implementation_sha256": {
            name: hashlib.sha256((repository / name).read_bytes()).hexdigest() for name in code_paths
        },
    }  # Preserve provenance without asserting that uncommitted code has a new Git commit.
    record["checkout_commit"] = subprocess.check_output(
        ["git", "-C", str(repository), "rev-parse", "HEAD"], text=True
    ).strip()  # Record the existing checkout commit.
    record["working_tree_changed"] = bool(
        subprocess.check_output(["git", "-C", str(repository), "status", "--porcelain"], text=True).strip()
    )  # Distinguish applied-but-uncommitted code from a clean commit.
    stage = "readiness"  # Track which boundary failed if the check stops.
    # Keep the operation inside this boundary so its failure takes the handler below.
    try:  # Save a factual failure record instead of presenting partial success as completion.
        deadline = time.monotonic() + 40  # Bound the startup wait to forty seconds plus one request timeout.
        # Supply while True: # Retry only readiness while the local container starts. in the surrounding while statement.  # noqa: E501
        while True:  # Retry only readiness while the local container starts.
            # Keep the operation inside this boundary so its failure takes the handler below.
            try:  # Treat a temporary connection failure like an unavailable readiness response.
                status, ready = request_json(
                    args.base_url.rstrip("/") + "/health"
                )  # Check the actual RAG endpoint without generation.
                write_json(
                    args.output_dir / "readiness.json", {"http_status": status, "body": ready}
                )  # Preserve the latest observed readiness response.
                # Select this path when status == 200.
                if status == 200:  # Inspect identity only after a successful readiness response.
                    break  # Finish the startup wait.
            except (URLError, TimeoutError, ConnectionError):  # Allow a short container startup delay.
                pass  # The deadline below bounds repeated connection attempts.
            # Detect the case reported as “RAG readiness did not succeed; inspect the container logs”.
            if time.monotonic() >= deadline:  # Stop instead of waiting indefinitely on a broken service.
                raise RuntimeError(
                    "RAG readiness did not succeed; inspect the container logs"
                )  # Point to the next useful diagnostic.
            time.sleep(1)  # Wait briefly before checking readiness again.
        # Detect the case reported as “The running service selected a different index identity or count”.
        if ready.get("status") != "ok" or any(
            ready.get(key) != value for key, value in expected.items()
        ):  # Require the intended restored index rather than any healthy process.
            raise RuntimeError(
                "The running service selected a different index identity or count"
            )  # Reject a wrong database configuration.
        record["readiness"] = ready  # Retain the observed index identity.
        # Select this path when args.generate.
        if args.generate:  # Make a model request only when explicitly selected.
            stage = "generation"  # Attribute any later failure to the real request stage.
            payload = {
                "query": "Window repairs: summarize the retrieved LPC rules and historical permit examples. State when the supplied context is insufficient.",  # noqa: E501
                "property_context": {
                    "test_purpose": "RAG integration smoke check; no real property or model prediction supplied."
                },
                "prediction": {},
            }  # Use a transparent test request without inventing a CatBoost prediction.
            write_json(args.output_dir / "request.json", payload)  # Save the exact non-secret request.
            status, response = request_json(
                args.base_url.rstrip("/") + "/query", payload, timeout=180
            )  # Make exactly one POST; generation failures are not retried.
            write_json(
                args.output_dir / "response.json", {"http_status": status, "body": response}
            )  # Preserve the actual success or failure response.
            # Detect the case reported as “RAG request failed with HTTP”.
            if status != 200 or response.get("error"):  # Treat explicit service errors as failed integration.
                raise RuntimeError(
                    f"RAG request failed with HTTP {status}: {response.get('error', 'unknown error')}"
                )  # Retain the precise stage and error code.
            # Process each (key, placeholder) from (('retrieved_rules', 'No rules found.'), ('retrieved_permits', 'No permits found.'), ('report', '')).  # noqa: E501
            for key, placeholder in (
                ("retrieved_rules", "No rules found."),
                ("retrieved_permits", "No permits found."),
                ("report", ""),
            ):  # Require real retrieval content and a generated report.
                value = response.get(key)  # Inspect the actual returned field.
                # Detect the case reported as “The successful response has no usable”.
                if (
                    not isinstance(value, str)
                    or not value.strip()
                    or value == placeholder
                    or value.startswith("LLM generation warning:")
                ):  # Reject empty content and the old warning fallback.
                    raise RuntimeError(
                        f"The successful response has no usable {key}"
                    )  # Avoid accepting a superficial HTTP success.
            # Detect the case reported as “The request used a different index from the restore receipt”.
            if any(
                response.get("index", {}).get(key) != value for key, value in expected.items()
            ):  # Recheck the index used during the POST.
                raise RuntimeError(
                    "The request used a different index from the restore receipt"
                )  # Detect an unexpected index selection.
            record["status"] = "RAG_SERVING_SMOKE_PASSED"  # Mark completion only after the actual RAG request succeeds.
        else:  # A readiness-only invocation establishes no generated-answer result.
            record["status"] = "RAG_INDEX_READY"  # Keep the narrower success label explicit.
    except Exception as exc:  # Preserve the stage and error without inventing a successful run.
        record.update(status="FAILED", failed_stage=stage, error=str(exc))  # Record the observed failure.
        write_json(args.output_dir / "serving-check.json", record)  # Save diagnostics for the next repair.
        raise SystemExit(str(exc)) from exc  # Return a failing shell status.
    write_json(
        args.output_dir / "serving-check.json", record
    )  # Save only the state this invocation actually established.
    print(
        json.dumps({"status": record["status"], "evidence": str(args.output_dir), **expected}, indent=2)
    )  # Print a small factual result.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Allow use directly from the repository's scripts directory.
    main()  # Execute the check.
