"""Run inside the explicitly selected caller to check its real network boundary."""

import json  # Return a small, machine-readable caller result.
import os  # Read optional addresses supplied by the caller's own deployment.
import urllib.request  # Avoid adding Chroma or Google dependencies to a teammate's running image.
from urllib.parse import urlsplit  # Split a local Chroma address for the optional direct SDK check.

chroma_url = os.getenv("NICK_CHROMA_URL", "http://chroma:8000").rstrip("/")  # Default to the attached local Compose network.
retrieval_url = os.getenv("NICK_RETRIEVAL_URL", "http://rag_http:8001/retrieve")  # Use the retrieval-only application route.

with urllib.request.urlopen(chroma_url + "/api/v2/heartbeat", timeout=15) as response:  # Contact the actual Chroma listener from the caller.
    heartbeat = json.load(response)  # Confirm that the response is parseable JSON.
if not isinstance(heartbeat, dict) or type(heartbeat.get("nanosecond heartbeat")) is not int or heartbeat["nanosecond heartbeat"] <= 0:  # Reject an unrelated JSON response.
    raise RuntimeError("The selected Chroma listener did not return a heartbeat object")

request = urllib.request.Request(retrieval_url, data=json.dumps({"query": "window repairs"}).encode(),
                                 headers={"Content-Type": "application/json"})  # Query the separate server through the retrieval service.
with urllib.request.urlopen(request, timeout=180) as response:  # Exercise the caller's DNS, network, and application reachability.
    result = json.load(response)
index = result.get("index", {})  # Read the live collection description returned by the application.
expected = {"connection_mode": "http", "collection": "nyc_landmarks", "count": 21127,
            "data_version": "data-2026-10-26_v3", "index_build_id": "rag-20261101-174719-62c46847"}
if any(index.get(key) != value for key, value in expected.items()):  # Require the selected version and HTTP mode.
    raise RuntimeError("Caller reached a different index or an embedded RAG service")
if "report" in result or result.get("generation_performed") is not False:  # Keep this boundary probe free of Gemini generation.
    raise RuntimeError("Retrieval-only endpoint unexpectedly generated a report")
retrieved = {}  # Preserve the observed IDs without storing full records in this compact check.
for kind in ("rule", "permit"):
    matches = result.get("matches", {}).get(kind, [])  # Require both parts of the RAG corpus.
    if not matches or any(item.get("metadata", {}).get("type") != kind for item in matches):
        raise RuntimeError(f"Caller retrieval has no valid {kind} matches")
    retrieved[kind] = [item["id"] for item in matches]  # Record what the caller actually received.
direct_status = "NOT_REQUESTED"  # Keep transport readiness separate from the caller's installed Chroma SDK.
if os.getenv("CHROMA_CALLER_DIRECT") == "1":
    import chromadb  # Require this dependency in the caller image; do not modify the running image to install it.
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2  # Match the existing corpus embeddings.
    if chromadb.__version__ != "1.5.9":
        raise RuntimeError("Use chromadb==1.5.9 in the actual caller environment for this handoff")
    address = urlsplit(chroma_url)
    if address.scheme != "http" or not address.hostname or address.path not in ("", "/"):
        raise RuntimeError("This local peer probe expects the same-network HTTP Chroma address")
    client = chromadb.HttpClient(host=address.hostname, port=address.port or 8000)
    collection = client.get_collection("nyc_landmarks", embedding_function=None)
    if collection.count() != 21127:
        raise RuntimeError("The direct caller SDK reached another collection")
    embedding = ONNXMiniLM_L6_V2()(["window repairs"])  # Download/cache the query model only if this caller lacks it.
    for kind in ("rule", "permit"):
        response = collection.query(query_embeddings=embedding, n_results=1, where={"type": kind})
        if not (response.get("ids") or [[]])[0]:
            raise RuntimeError(f"The direct caller SDK returned no {kind} result")
    client.close()  # Release the caller-side test connection after the actual queries finish.
    direct_status = "PASSED"
print(json.dumps({"status": "CHROMA_CALLER_BOUNDARY_PASSED", "chroma_url": chroma_url,
                  "retrieval_url": retrieval_url, "retrieved_ids": retrieved,
                  "direct_chroma_query": direct_status,
                  "scope": "Network and retrieval boundary only; this does not execute the orchestrator /analyze handler."}))
