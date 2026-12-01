"""Run inside the explicitly selected caller to check its real network boundary."""

import json  # Return a small, machine-readable caller result.
import os  # Read optional addresses supplied by the caller's own deployment.
import urllib.request  # Avoid adding Chroma or Google dependencies to a teammate's running image.
from urllib.parse import urlsplit  # Split a local Chroma address for the optional direct SDK check.

chroma_url = os.getenv("NICK_CHROMA_URL", "http://chroma:8000").rstrip(
    "/"
)  # Default to the attached local Compose network.
retrieval_url = os.getenv(
    "NICK_RETRIEVAL_URL", "http://rag_http:8001/retrieve"
)  # Use the retrieval-only application route.

with urllib.request.urlopen(
    chroma_url + "/api/v2/heartbeat", timeout=15
) as response:  # Contact the actual Chroma listener from the caller.
    heartbeat = json.load(response)  # Confirm that the response is parseable JSON.
if (
    not isinstance(heartbeat, dict)
    or type(heartbeat.get("nanosecond heartbeat")) is not int
    or heartbeat["nanosecond heartbeat"] <= 0
):  # Reject an unrelated JSON response.
    raise RuntimeError(
        "The selected Chroma listener did not return a heartbeat object"
    )  # Reject a listener that responds with JSON but does not implement the expected Chroma heartbeat.

request = urllib.request.Request(
    retrieval_url,
    data=json.dumps(
        {"query": "window repairs"}
    ).encode(),  # Send the reproducible query through the caller's selected retrieval URL.
    headers={"Content-Type": "application/json"},
)  # Query the separate server through the retrieval service.
with urllib.request.urlopen(
    request, timeout=180
) as response:  # Exercise the caller's DNS, network, and application reachability.
    result = json.load(response)  # Parse the RAG response produced across the caller's actual network boundary.
index = result.get("index", {})  # Read the live collection description returned by the application.
expected = {
    "connection_mode": "http",
    "collection": "nyc_landmarks",
    "count": 21127,  # Require HTTP mode, the selected collection, and its expected record count.
    "data_version": "data-2026-10-26_v3",
    "index_build_id": "rag-20261101-174719-62c46847",
}  # Match the dataset release and exact index build used for the handoff.
if any(index.get(key) != value for key, value in expected.items()):  # Require the selected version and HTTP mode.
    raise RuntimeError(
        "Caller reached a different index or an embedded RAG service"
    )  # Keep an unrelated artifact or embedded service from passing this HTTP integration check.
if (
    "report" in result or result.get("generation_performed") is not False
):  # Keep this boundary probe free of Gemini generation.
    raise RuntimeError(
        "Retrieval-only endpoint unexpectedly generated a report"
    )  # Reject generation side effects in the retrieval-only caller probe.
retrieved = {}  # Preserve the observed IDs without storing full records in this compact check.
for kind in ("rule", "permit"):  # Validate rule and permit matches separately because both are required prompt context.
    matches = result.get("matches", {}).get(kind, [])  # Require both parts of the RAG corpus.
    if not matches or any(
        item.get("metadata", {}).get("type") != kind for item in matches
    ):  # Require at least one match and the expected source-type metadata for every returned item.
        raise RuntimeError(
            f"Caller retrieval has no valid {kind} matches"
        )  # Report which source category failed to return a valid result.
    retrieved[kind] = [item["id"] for item in matches]  # Record what the caller actually received.
direct_status = "NOT_REQUESTED"  # Keep transport readiness separate from the caller's installed Chroma SDK.
if (
    os.getenv("CHROMA_CALLER_DIRECT") == "1"
):  # Run an SDK-level query only when this caller explicitly opts into that additional check.
    import chromadb  # Require this dependency in the caller image; do not modify the running image to install it.
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2  # Match the existing corpus embeddings.

    if chromadb.__version__ != "1.5.9":  # Require the same client version used for the verified Chroma handoff.
        raise RuntimeError(
            "Use chromadb==1.5.9 in the actual caller environment for this handoff"
        )  # Report an incompatible caller SDK without installing packages in its running image.
    address = urlsplit(chroma_url)  # Separate the host and port from the explicitly chosen local Chroma address.
    if (
        address.scheme != "http" or not address.hostname or address.path not in ("", "/")
    ):  # Keep this probe limited to the same-network plain-HTTP server it was designed to test.
        raise RuntimeError(
            "This local peer probe expects the same-network HTTP Chroma address"
        )  # Reject a malformed URL or a remote HTTPS target that needs a different authentication check.
    client = chromadb.HttpClient(
        host=address.hostname, port=address.port or 8000
    )  # Open the database API from inside the actual caller container.
    collection = client.get_collection(
        "nyc_landmarks", embedding_function=None
    )  # Use the existing collection with explicitly supplied query vectors rather than creating one.
    if collection.count() != 21127:  # Check that the SDK reached the expected populated snapshot.
        raise RuntimeError(
            "The direct caller SDK reached another collection"
        )  # Reject a different or incomplete collection before evaluating its query result.
    embedding = ONNXMiniLM_L6_V2()(["window repairs"])  # Download/cache the query model only if this caller lacks it.
    for kind in ("rule", "permit"):  # Exercise both source-type filters through the caller's installed SDK.
        response = collection.query(
            query_embeddings=embedding, n_results=1, where={"type": kind}
        )  # Retrieve one match per source type using the query embedding computed above.
        if not (response.get("ids") or [[]])[
            0
        ]:  # Require a nonempty first result list instead of treating a successful HTTP response as sufficient.
            raise RuntimeError(
                f"The direct caller SDK returned no {kind} result"
            )  # Name the category whose direct SDK query returned no result.
    client.close()  # Release the caller-side test connection after the actual queries finish.
    direct_status = "PASSED"  # Record SDK success only after both category queries complete.
print(
    json.dumps(
        {
            "status": "CHROMA_CALLER_BOUNDARY_PASSED",
            "chroma_url": chroma_url,  # Emit a compact result identifying the database endpoint actually reached.
            "retrieval_url": retrieval_url,
            "retrieved_ids": retrieved,  # Include the application URL and observed source IDs without copying full document contents.  # noqa: E501
            "direct_chroma_query": direct_status,  # Distinguish a requested SDK query from the standard HTTP/application-only probe.  # noqa: E501
            "scope": "Network and retrieval boundary only; this does not execute the orchestrator /analyze handler.",
        }
    )
)  # Limit the success claim to these connections rather than the orchestrator's full request handler.
