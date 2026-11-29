# Describe the scope of this component: Test the RAG API from an explicitly selected orchestrator container.
"""Test the RAG API from an explicitly selected orchestrator container."""

import argparse  # Require the actual caller container rather than guessing its name.
from datetime import datetime, timezone  # Keep the cross-container evidence distinct from host checks.
import json  # Pass a small non-secret probe specification over stdin.
from pathlib import Path  # Write evidence under the checkout's ignored runtime directory.
import re  # Accept ordinary Docker container names and IDs, not command options.
import subprocess  # Run one process inside the named caller container without invoking a shell.

import rag_handoff  # Reuse the selected artifact and image identities.

# The following notes describe the literal in order and preserve the exact text passed to its reader.
# Literal line 1. Open the literal Python script passed to docker exec.
# Literal line 2. Load JSON configuration, environment settings and stdin inside the actual caller container.
# Literal line 3. Create HTTP requests with Python’s standard library in the peer.
# Literal line 4. Preserve non-success HTTP responses for inspection.
# Literal line 5. Read the probe configuration from the invoking process.
# Literal line 6. Prefer an explicit test URL, then derive the RAG base URL from the caller’s settings.
# Literal line 7. Use the service DNS name configured inside the peer.
# Literal line 8. Supply the RAG service’s internal port.
# Literal line 9. Finish forming the absolute URL used for the requests.
# Literal line 10. Record the chosen URL and whether the peer or the caller supplied it.
# Literal line 11. Define one JSON request helper shared by health and generation.
# Literal line 12. Encode the optional request payload for a POST and leave health checks bodyless.
# Literal line 13. Join the base URL and API path and identify the JSON content type.
# Literal line 14. Attempt the HTTP request while retaining response status information.
# Literal line 15. Allow more time for generation than for a readiness check.
# Literal line 16. Catch a non-success HTTP response from the service.
# Literal line 17. Keep the HTTP exception as a readable response object.
# Literal line 18. Close the response after recording its contents.
# Literal line 19. Return both the HTTP status and the decoded JSON body.
# Literal line 20. Start the readiness and optional generation checks.
# Literal line 21. Ask the RAG application for its readiness record.
# Literal line 22. Reuse the captured readiness result in the following validations.
# Literal line 23. Reject an unsuccessful HTTP response or a service that reports itself unready.
# Literal line 24. Surface the failed readiness check as a probe failure.
# Literal line 25. Compare each pinned artifact field with what this service advertises.
# Literal line 26. Detect a value from a different restored index.
# Literal line 27. Name the mismatched artifact field for diagnosis.
# Literal line 28. Send a real generation request only when the operator opts in.
# Literal line 29. Use a synthetic window-repair question with deliberately empty model predictions.
# Literal line 30. Retain the synthetic request as evidence.
# Literal line 31. Send the query from the actual peer network.
# Literal line 32. Reuse the saved API response for validation.
# Literal line 33. Detect an HTTP failure or an application-level error in a successful HTTP response.
# Literal line 34. Report the failed cross-container query.
# Literal line 35. Require retrieved rules, permits and a generated report.
# Literal line 36. Reject missing, blank or non-text output fields.
# Literal line 37. Identify the missing output component.
# Literal line 38. Check the answer came from the index pinned in the probe configuration.
# Literal line 39. Report when the query and readiness checks used different indexes.
# Literal line 40. Mark successful generation and retrieval from the peer.
# Literal line 41. Handle a readiness-only probe.
# Literal line 42. Record successful connectivity without claiming a report was generated.
# Literal line 43. Convert a probe exception into a diagnostic result for the host.
# Literal line 44. Record the exception message alongside the failed status.
# Literal line 45. Emit the structured evidence to the outer handoff script.
# Literal line 46. Return a failing exit code when any requested check failed.
# Literal line 47. Close the embedded Python script without changing the bytes sent to the peer.
PROBE = r"""
import json, os, sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError
settings = json.loads(sys.stdin.readline())
base = settings.get("base_url") or "http://%s:%s" % (
    os.environ.get("RAG_SERVICE_HOST", "rag_service"),
    os.environ.get("RAG_SERVICE_PORT", "8001"),
)
record = {"base_url": base, "url_source": "explicit_probe_override" if settings.get("base_url") else "caller_HOST_PORT_environment"}
def request(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = Request(base.rstrip("/") + path, data=body, headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=180 if payload is not None else 15)
    except HTTPError as error:
        response = error
    with response:
        return {"http_status": response.status, "body": json.loads(response.read())}
try:
    record["readiness"] = request("/health")
    ready = record["readiness"]
    if ready["http_status"] != 200 or ready["body"].get("status") != "ok":
        raise RuntimeError("The configured RAG service is not ready")
    for key, value in settings["expected"].items():
        if ready["body"].get(key) != value:
            raise RuntimeError("The caller reached a different index: " + key)
    if settings["generate"]:
        payload = {"query": "Window repairs: summarize the retrieved LPC rules and historical permit examples. State when context is insufficient.", "property_context": {"test_purpose": "Cross-container RAG-only check; no real property or model prediction."}, "prediction": {}}
        record["request"] = payload
        record["response"] = request("/query", payload)
        response = record["response"]
        if response["http_status"] != 200 or response["body"].get("error"):
            raise RuntimeError("The cross-container RAG query failed")
        for key in ("retrieved_rules", "retrieved_permits", "report"):
            if not isinstance(response["body"].get(key), str) or not response["body"][key].strip():
                raise RuntimeError("The RAG response is missing " + key)
        if any(response["body"].get("index", {}).get(key) != value for key, value in settings["expected"].items()):
            raise RuntimeError("The query used another index")
        record["status"] = "PEER_RAG_QUERY_PASSED"
    else:
        record["status"] = "PEER_RAG_READY"
except Exception as error:
    record.update(status="FAILED", error=str(error))
print(json.dumps(record))
sys.exit(1 if record["status"] == "FAILED" else 0)
"""  # noqa: E501


# Probe a real service from the peer network without changing its application code.
def main():  # Probe a real service from the peer network without changing its application code.
    # For parser, call argparse.ArgumentParser to complete this step.
    parser = argparse.ArgumentParser(description=__doc__)
    # Accept --repo for this command.
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    # Accept --container for this command.
    parser.add_argument("--container", required=True)
    # Accept --base-url for this command.
    parser.add_argument(
        "--base-url", help="Optional explicit probe URL; this does not change the caller's application settings"
    )
    # Accept --generate for this command.
    parser.add_argument("--generate", action="store_true", help="Make one real Gemini-backed query from the peer")
    # For args, read the command-line choices.
    args = parser.parse_args()
    # Detect the case reported as “Use the actual Docker container name or ID”.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.container):
        # Stop this operation and report Use the actual Docker container name or ID.
        raise SystemExit("Use the actual Docker container name or ID.")
    # For state, call rag_handoff.load_state with args.repo.resolve().
    state = rag_handoff.load_state(args.repo.resolve())
    # For receipt, read structured evidence from state['restore_receipt'].
    receipt = rag_handoff.read_json(state["restore_receipt"])
    # For settings, assemble fields base_url, generate, expected.
    settings = {
        # Supply base url in the structured record that encloses this entry.
        "base_url": args.base_url,
        # Supply generate in the structured record that encloses this entry.
        "generate": args.generate,
        # Supply expected in the structured record that encloses this entry.
        "expected": {
            "data_version": receipt["data_version"],
            "index_build_id": receipt["index_build_id"],
            "count": receipt["expected_counts"]["total"],
        },
        # Finish constructing settings.
    }
    # Python -c leaves stdin available for the small probe specification; no auth token is passed.
    # For result, run the selected external program and capture its completion status.
    result = subprocess.run(
        ["docker", "exec", "-i", args.container, "python", "-c", PROBE],
        input=json.dumps(settings) + "\n",
        text=True,
        capture_output=True,
    )
    # For record, assemble fields created_utc, caller_container, manifest, snapshot, scope.
    record = {
        # Supply created utc in the structured record that encloses this entry.
        "created_utc": datetime.now(timezone.utc).isoformat(),
        # Supply caller container in the structured record that encloses this entry.
        "caller_container": args.container,
        # Supply manifest in the structured record that encloses this entry.
        "manifest": receipt["manifest"],
        "snapshot": receipt["snapshot"],
        # Supply scope in the structured record that encloses this entry.
        "scope": "caller-container to RAG HTTP boundary; not a complete /analyze request",
        # Finish constructing record.
    }
    # Attempt the following operation within its explicit error-handling scope.
    try:
        # For record['probe'], decode the serialized JSON into fields the caller can inspect.
        record["probe"] = json.loads(result.stdout)
    # Handle json.JSONDecodeError while preserving the documented failure path.
    except json.JSONDecodeError:
        # For record['probe'], assemble fields status, error.
        record["probe"] = {
            "status": "FAILED",
            "error": "The caller could not execute the Python HTTP probe; inspect the local diagnostic log.",
        }
    # For directory, resolve the relative path args.repo.resolve() / 'var/rag-handoff/evidence' / rag_handoff.stamp('peer').  # noqa: E501
    directory = args.repo.resolve() / "var/rag-handoff/evidence" / rag_handoff.stamp("peer")
    # Create the destination directory directory.
    directory.mkdir(parents=True)
    # Write the structured record to directory / 'peer-check.json'.
    rag_handoff.write_json(directory / "peer-check.json", record)
    # Write the assembled text to (directory / 'peer-stderr.log').
    (directory / "peer-stderr.log").write_text(result.stderr, encoding="utf-8")
    # Display the current command’s result.
    print(
        json.dumps(
            {
                "status": record["probe"]["status"],
                "evidence": str(directory / "peer-check.json"),
                "base_url": record["probe"].get("base_url"),
            },
            indent=2,
        )
    )
    # Select this path when result.returncode or record['probe']['status'] == 'FAILED'.
    if result.returncode or record["probe"]["status"] == "FAILED":
        # Stop this operation and report SystemExit(1).
        raise SystemExit(1)


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":
    # Call main to complete this step.
    main()
