#!/usr/bin/env bash
# Check the backend that serves the live cases without calling Vertex Predict or Gemini.
set -euo pipefail
name=${M4_RAG_CONTAINER:-m4-liam-rag}
port=${M4_RAG_PORT:-18001}

echo "Checking Docker from WSL (10-second limit)..."
if ! timeout -k 2s 10s docker ps --format '{{.Names}}' | grep -Fx -- "$name" >/dev/null; then
    echo "Cannot find the running container '$name', or Docker did not respond. Check Docker Desktop and the RAG terminal." >&2
    exit 1
fi

echo "Checking the RAG container's own Google credentials (no token will be printed)..."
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
    echo "Check Docker networking/proxy and the read-only ADC mount used by the RAG startup script. An HTTP reply from WSL alone cannot verify either." >&2
    exit 1
fi

echo "Checking the live index and warming one retrieval (the embedding download on a fresh container can take time)..."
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
