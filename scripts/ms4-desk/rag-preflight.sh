#!/usr/bin/env bash
# Run the standalone retrieval diagnostics with the Bash shell.
# Check the backend that serves the live cases without calling Vertex Predict or Gemini.
# Abort on a failed command, missing variable or failing pipeline component.
set -euo pipefail
# Check that the standalone RAG container exists and the Docker daemon responds.
# Select the running RAG container by its configured name.
name=${M4_RAG_CONTAINER:-m4-liam-rag}
# Select the loopback port of its HTTP service.
port=${M4_RAG_PORT:-18001}

# Announce the bounded Docker connectivity probe.
echo "Checking Docker from WSL (10-second limit)..."
# Look up the exact container name with a ten-second timeout and a two-second kill grace period.
if ! timeout -k 2s 10s docker ps --format '{{.Names}}' | grep -Fx -- "$name" >/dev/null; then
    # Explain the possible daemon or missing-container failure and identify where to look.
    echo "Cannot find the running container '$name', or Docker did not respond. Check Docker Desktop and the RAG terminal." >&2
    # Stop the diagnostic when Docker cannot establish that the container is running.
    exit 1
# End the container-presence guard.
fi

# Refresh the container's own application credential to test its outbound path to Google.
# Explain that the next check tests credentials inside the container.
echo "Checking the RAG container's own Google credentials (no token will be printed)..."
# Line 1 of 22 below: Run the unbuffered Python probe inside the selected container with an outer time limit.
# Line 2 of 22 below: Import process control, alarm handling and diagnostic output helpers.
# Line 3 of 22 below: Import the default Google credential provider.
# Line 4 of 22 below: Import the HTTP transport used to refresh those credentials.
# Line 6 of 22 below: Define the handler for a provider call that exceeds the inner timeout.
# Line 7 of 22 below: Report the credential timeout on stderr immediately.
# Line 8 of 22 below: Terminate the stuck probe process with an unsuccessful status.
# Line 10 of 22 below: Register that handler for the process alarm signal.
# Line 11 of 22 below: Limit this credential refresh to 25 seconds.
# Line 12 of 22 below: Guard credential resolution and token refresh as one diagnostic operation.
# Line 13 of 22 below: Resolve the container's application credentials with the cloud-platform scope.
# Line 14 of 22 below: Contact the provider to refresh the selected credentials.
# Line 15 of 22 below: Check that a credential token was obtained.
# Line 16 of 22 below: Treat a completed refresh with no token as failure.
# Line 17 of 22 below: Catch credential loading and refresh exceptions for the caller.
# Line 18 of 22 below: Identify the exception class without printing authentication details.
# Line 19 of 22 below: Return failure to the enclosing shell check.
# Line 20 of 22 below: Cancel the alarm once credentials have refreshed.
# Line 21 of 22 below: Confirm the successful refresh without displaying the credential.
# Line 22 of 22 below: Finish the quoted program and handle a failed docker exec as a shell condition.
if ! timeout -k 2s 35s docker exec "$name" /app/rag_service/.venv/bin/python -u -c '
import os, signal, sys
import google.auth
from google.auth.transport.requests import Request

def expired(*_):
    print("Credential refresh timed out in the container.", file=sys.stderr, flush=True)
    os._exit(1)

signal.signal(signal.SIGALRM, expired)
signal.alarm(25)
try:
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    credentials.refresh(Request())
    if not credentials.token:
        raise RuntimeError("Empty token")
except Exception as exc:
    print("Credential refresh failed in the container (" + type(exc).__name__ + ").", file=sys.stderr)
    sys.exit(1)
signal.alarm(0)
print("Container credential refresh succeeded.")
'; then
    # Direct troubleshooting to the container network and ADC mount.
    echo "Check Docker networking/proxy and the read-only ADC mount used by the RAG startup script. An HTTP reply from WSL alone cannot verify either." >&2
    # Stop before retrieval because the credential preflight failed.
    exit 1
# Finish the credential preflight branch.
fi

# Exercise the local RAG endpoint with a real evidence query that skips report generation.
# Announce the readiness and retrieval probes and account for embedding warm-up.
echo "Checking the live index and warming one retrieval (the embedding download on a fresh container can take time)..."
# Line 1 of 29 below: Run the Python HTTP probe and pass the configured loopback port as its argument.
# Line 2 of 29 below: Import JSON conversion for the request and responses.
# Line 3 of 29 below: Import command-line argument access and diagnostic exit handling.
# Line 4 of 29 below: Import exceptions raised by urllib's transport.
# Line 5 of 29 below: Import the direct HTTP request helpers.
# Line 7 of 29 below: Read the host port supplied by the shell.
# Line 8 of 29 below: Construct the local service URL from the configured port.
# Line 9 of 29 below: Use a direct loopback connection even when the host shell defines a proxy.
# Line 10 of 29 below: Handle health and retrieval errors together for this preflight.
# Line 11 of 29 below: Contact the service's health endpoint with a short deadline.
# Line 12 of 29 below: Decode its readiness payload.
# Line 13 of 29 below: Require a healthy response from the expected RAG service.
# Line 14 of 29 below: Reject a response identifying another service or an unready index.
# Line 15 of 29 below: Show the index build and count before the potentially slower warm-up begins.
# Line 16 of 29 below: Use the full sample door description as the search query.
# Line 17 of 29 below: Encode the query as a JSON body for the retrieval-only endpoint.
# Line 18 of 29 below: Set the request's JSON media type.
# Line 19 of 29 below: Give the initial embedding lookup and retrieval up to two minutes.
# Line 20 of 29 below: Decode the lists of retrieved records.
# Line 21 of 29 below: Select the mapping containing the different evidence types.
# Line 22 of 29 below: Take the rule matches, defaulting to an empty list if absent.
# Line 23 of 29 below: Take the permit records, defaulting to an empty list if absent.
# Line 24 of 29 below: Check for both evidence types and require that no generation was performed.
# Line 25 of 29 below: Flag a retrieval response that violates the preflight contract.
# Line 26 of 29 below: Print separate counts for the retrieved rule and permit references.
# Line 27 of 29 below: Convert transport, decoding and response-shape failures into an operator diagnostic.
# Line 28 of 29 below: Tell the operator to inspect the RAG log before repeating this preflight.
# Line 29 of 29 below: End the embedded Python program and return its status.
python3 - "$port" <<'PY'
import json
import sys
import urllib.error
import urllib.request

port = int(sys.argv[1])
base = f"http://127.0.0.1:{port}"
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with client.open(base + "/health", timeout=8) as response:
        health = json.load(response)
    if health.get("status") != "ok" or health.get("service") != "rag_service":
        raise ValueError("unexpected RAG health response")
    print(f"RAG index: {health.get('index_build_id')} ({health.get('count')} entries)", flush=True)
    query = {"query": "Replace the historic main entrance door on the front facade."}
    request = urllib.request.Request(base + "/retrieve", data=json.dumps(query).encode(),
                                     headers={"Content-Type": "application/json"})
    with client.open(request, timeout=120) as response:
        result = json.load(response)
    matches = result.get("matches", {})
    rules = matches.get("rule", [])
    permits = matches.get("permit", [])
    if not rules or not permits or result.get("generation_performed") is not False:
        raise ValueError("expected rule and permit matches from retrieval-only route")
    print(f"Retrieval-only check passed: {len(rules)} rule match(es), {len(permits)} permit match(es).")
except (OSError, ValueError, AttributeError, urllib.error.URLError) as exc:
    sys.exit(f"RAG preflight failed: {exc}. Check the RAG terminal, then rerun this preflight.")
PY
