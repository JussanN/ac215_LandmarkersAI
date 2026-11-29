"""Verify the selected M3 collection through Chroma's actual HTTP interface."""

import argparse  # Accept the same endpoint from a developer or Nick's runtime.
from datetime import datetime, timezone  # Record when a successful check actually happened.
from importlib.metadata import version  # Check the querying client's locked version.
import json  # Write small shareable evidence without document contents or credentials.
import math  # Reject malformed query distances and embedding values.
import os  # Pass connection choices to the shared authenticated client factory.
from pathlib import Path  # Read the optional producer manifest and write one evidence file.
from src.chroma_server import (
    BUILD_ID,
    CHROMA_VERSION,
    COLLECTION,
    DATA_VERSION,
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EXPECTED_COUNTS,
)  # Share the server's expected artifact contract.

EXPECTED_QUERY_IDS = {"rule": "rule_368", "permit": "permit_3735"}  # Preserve the earlier verified query's top results.
QUERY = "window repairs"  # Use the same probe as the original local and remote restoration checks.


def type_count(collection, label):  # Measure each source type without downloading document text or vectors.
    offset = 0  # Start at the first result matching this type.
    seen = set()  # Detect unexpected duplicate IDs across the paginated response.
    while True:  # Continue until the server returns its final partial page.
        ids = collection.get(where={"type": label}, limit=1000, offset=offset, include=[]).get(
            "ids"
        )  # Request only record identifiers.
        if not isinstance(ids, list) or any(
            not isinstance(item, str) or not item for item in ids
        ):  # Require a valid list of record IDs.
            raise RuntimeError(
                "Chroma returned malformed record identifiers"
            )  # Stop instead of claiming an observed count.
        if len(set(ids)) != len(ids) or seen.intersection(
            ids
        ):  # Reject duplicates that would inflate the measured count.
            raise RuntimeError(
                "Chroma returned duplicate IDs during the count check"
            )  # Keep the integrity check meaningful.
        seen.update(ids)  # Retain only small identifiers for the current source type.
        offset += len(ids)  # Advance to the next server page.
        if len(ids) < 1000:  # A partial page marks the end of this filtered collection.
            return offset  # Report the actual number observed over HTTP.


def verify_http(client, embedding_function=None, expected_counts=None, require_known_ids=True):
    """Measure the live server; optional injected expectations are for isolated synthetic tests."""
    expected = (
        EXPECTED_COUNTS if expected_counts is None else expected_counts
    )  # Production CLI always uses the pinned real-data counts.
    heartbeat = client.heartbeat()  # Require a real successful HTTP heartbeat before opening a collection.
    if type(heartbeat) is not int or heartbeat <= 0:  # Reject an invalid heartbeat body.
        raise RuntimeError(
            "Chroma HTTP heartbeat was not a positive integer"
        )  # Do not confuse a proxy response with a working database.
    server_version = client.get_version()  # Read the version reported by the running server.
    if server_version not in (
        "1.0.0",
        CHROMA_VERSION,
    ):  # Chroma 1.5.9's tested Rust server reports API version 1.0.0 rather than its package version.
        raise RuntimeError(
            f"Unexpected Chroma server version: {server_version}"
        )  # Require a deliberate compatibility change.
    if embedding_function is None:  # Use the original embedding implementation for real requests.
        from chromadb.utils.embedding_functions import (
            ONNXMiniLM_L6_V2,
        )  # Load the local ONNX embedding function only for a retrieval check.

        embedding_function = (
            ONNXMiniLM_L6_V2()
        )  # Preserve all-MiniLM-L6-v2 rather than switching to another tutorial's model.
    collection = client.get_collection(
        name=COLLECTION, embedding_function=None
    )  # Use explicit query vectors and preserve the producer's stored default-embedding configuration.
    actual = {
        "rule": type_count(collection, "rule"),
        "permit": type_count(collection, "permit"),
        "total": collection.count(),
    }  # Measure all counts through the HTTP client.
    if (
        actual != expected or actual["rule"] + actual["permit"] != actual["total"]
    ):  # Detect missing inputs, extra types, or an unintended collection.
        raise RuntimeError(
            f"Chroma counts differ from the selected artifact: {actual}"
        )  # Preserve the exact measured mismatch for diagnosis.
    sample = collection.get(limit=1, include=["embeddings"]).get(
        "embeddings"
    )  # Check one stored vector's actual dimension.
    if (
        sample is None or len(sample) != 1 or len(sample[0]) != EMBEDDING_DIMENSION
    ):  # Reject a collection built in another embedding space.
        raise RuntimeError("Stored embedding dimension is not 384")  # Avoid a misleading successful count-only check.
    query_vectors = embedding_function(
        [QUERY]
    )  # Embed the probe with the same local model used for the persisted documents.
    if (
        len(query_vectors) != 1
        or len(query_vectors[0]) != EMBEDDING_DIMENSION
        or not all(math.isfinite(float(value)) for value in query_vectors[0])
    ):  # Validate the produced query vector before sending it.
        raise RuntimeError(
            "Query embedding is not a finite 384-dimensional vector"
        )  # Make an embedding-runtime failure explicit.
    retrieved = {}  # Record small result identities for the evidence handoff.
    for label in ("rule", "permit"):  # Require successful retrieval from both evidence sources.
        result = collection.query(
            query_embeddings=query_vectors,
            n_results=1,
            where={"type": label},
            include=["documents", "metadatas", "distances"],
        )  # Exercise the real network query against the selected source type.
        ids = result.get("ids")  # Inspect the returned record identity.
        documents = result.get(
            "documents"
        )  # Check that retrieval supplies usable context rather than an empty vector match.
        metadata = result.get("metadatas")  # Confirm the returned evidence type.
        distances = result.get("distances")  # Require a numeric nearest-neighbor result.
        if (
            not ids
            or len(ids) != 1
            or len(ids[0]) != 1
            or not documents
            or not documents[0]
            or not isinstance(documents[0][0], str)
            or not documents[0][0].strip()
        ):  # Reject empty or malformed query results.
            raise RuntimeError(f"Chroma returned no usable {label} context")  # Stop before reporting retrieval success.
        if (
            not metadata
            or not metadata[0]
            or not isinstance(metadata[0][0], dict)
            or metadata[0][0].get("type") != label
        ):  # Keep the source-type filter meaningful.
            raise RuntimeError(
                f"Chroma returned the wrong metadata type for {label}"
            )  # Detect an unexpected response shape or content.
        if (
            not distances or not distances[0] or not math.isfinite(float(distances[0][0]))
        ):  # Require a real finite distance.
            raise RuntimeError(f"Chroma returned no finite {label} distance")  # Reject a malformed similarity result.
        if (
            require_known_ids and ids[0][0] != EXPECTED_QUERY_IDS[label]
        ):  # Compare this query with the original artifact's accepted probe.
            raise RuntimeError(
                f"Unexpected top {label} result: {ids[0][0]}"
            )  # Surface a changed index or embedding configuration.
        retrieved[label] = ids[0]  # Keep record IDs but omit potentially large text from the evidence.
    return {
        "status": "CHROMA_HTTP_VERIFIED",
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "server_version": server_version,
        "client_package_version": version("chromadb"),
        "version_identity_note": "The tested Chroma 1.5.9 Rust server reports 1.0.0 through its version API; the locked image and startup wrapper establish the deployed package version.",  # noqa: E501
        "collection": COLLECTION,
        "counts": actual,
        "embedding": {"model": EMBEDDING_MODEL, "dimension": EMBEDDING_DIMENSION},
        "query": QUERY,
        "retrieved_ids": retrieved,
        "verification_scope": "HTTP heartbeat, reported API version, counts, vector dimension, and retrieval; no Gemini generation or end-to-end orchestration",  # noqa: E501
    }  # Report only what this process actually checked.


def write_evidence(path, result):  # Preserve a small result file only after the full live check succeeds.
    target = Path(path)  # Use the caller's explicit ignored runtime or evidence path.
    target.parent.mkdir(parents=True, exist_ok=True)  # Create the destination folder when needed.
    temporary = target.with_name(target.name + ".tmp")  # Avoid a partially written success record.
    temporary.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )  # Write readable results without authentication headers.
    temporary.replace(target)  # Atomically select the completed evidence file.


def main():  # Run the same checker from a local probe container or Nick's caller environment.
    parser = argparse.ArgumentParser(description=__doc__)  # Describe the verification boundaries in --help.
    parser.add_argument(
        "--host", help="Hostname only; configure SSL and port separately"
    )  # Match the shared client helper's explicit host/port contract.
    parser.add_argument("--port", type=int)  # Use 8000 inside the local Docker network or the selected remote port.
    parser.add_argument("--ssl", action="store_true")  # Enable HTTPS when connecting to the deployed service.
    parser.add_argument(
        "--id-token-file", type=Path
    )  # Read a short-lived user token from a mounted file without printing it.
    parser.add_argument("--audience")  # Request an ID token from workload ADC for the private service's URL.
    parser.add_argument("--output", type=Path)  # Save evidence only when all strict production checks pass.
    args = parser.parse_args()  # Read endpoint options without placing secrets in command-line arguments.
    for key, value in (
        ("CHROMA_SERVER_HOST", args.host),
        ("CHROMA_SERVER_PORT", args.port),
        ("CHROMA_ID_TOKEN_FILE", args.id_token_file),
        ("CHROMA_ID_TOKEN_AUDIENCE", args.audience),
    ):  # Use the same connection settings as the RAG application.
        if value is not None:  # Preserve environment-provided defaults when a flag was omitted.
            os.environ[key] = str(value)  # Scope the setting to this checker process.
    if args.ssl:  # Explicitly enable TLS when requested by the caller.
        os.environ["CHROMA_SERVER_SSL"] = "1"  # Reuse the shared connection helper's SSL convention.
    os.environ["CHROMA_REQUIRE_HTTP"] = "1"  # Forbid silently falling back to a local database.
    if version("chromadb") != CHROMA_VERSION:  # Keep this verification on the same pinned implementation as the server.
        raise RuntimeError(
            f"Expected Chroma client version {CHROMA_VERSION}"
        )  # Reject an unverified client/server combination.
    from src.vector_db import get_chroma_client  # Reuse the application's connection and token-refresh implementation.

    client = get_chroma_client()  # Open the same configured HTTP connection as the RAG application.
    try:  # Close the network client even if a strict content check fails.
        result = verify_http(client)  # Connect and perform all read-only database checks.
    finally:  # Release the HTTP client's connection pool after this one-shot check.
        client.close()  # Use the lifecycle method available in the pinned Chroma client.
    result.update(
        expected_data_version=DATA_VERSION, expected_index_build_id=BUILD_ID
    )  # Label expected provenance without pretending the native API returns a GCS receipt.
    if args.output:  # Evidence storage is optional for an interactive connection check.
        write_evidence(args.output, result)  # Save only a completed result.
    print(json.dumps(result, indent=2, sort_keys=True))  # Show safe evidence without credentials or source documents.


if __name__ == "__main__":  # Keep module imports safe for focused tests.
    main()  # Execute the actual HTTP verification.
