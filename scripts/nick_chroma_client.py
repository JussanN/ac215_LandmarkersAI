"""Example direct Chroma client: run in the locked RAG image or a compatible caller environment."""

import json  # Show the actual retrieved context in a readable response.
import os  # Let the caller choose its actual service host/port and optional authentication.
import sys  # Accept a query without changing the example source.
from pathlib import Path  # Resolve repository imports when this example runs from the scripts directory.
from src.vector_db import get_chroma_client  # Share HTTPS/token handling with the RAG application.
from chromadb.utils.embedding_functions import (
    ONNXMiniLM_L6_V2,
)  # Match the model that created the existing 384-dimensional vectors.

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "services/rag_service")
)  # Reuse the reviewed client helper when run from the repo.

if not os.getenv("CHROMA_SERVER_HOST"):  # Require an explicit host to prevent accidental embedded access.
    raise SystemExit(
        "Set CHROMA_SERVER_HOST and CHROMA_SERVER_PORT for the running server first."
    )  # Stop before the shared helper could choose embedded mode because no server was configured.
query = " ".join(sys.argv[1:]).strip() or "window repairs"  # Use the reproducible smoke query by default.
client = get_chroma_client()  # Resolve the configured Chroma HTTP endpoint.
collection = client.get_collection(
    "nyc_landmarks", embedding_function=None
)  # Do not create or overwrite the shared collection.
embeddings = ONNXMiniLM_L6_V2()([query])  # Embed the query using the same model as the saved corpus.
if len(embeddings[0]) != 384:  # Guard against an accidental model/dimension substitution.
    raise RuntimeError(
        "The selected query embedding is not 384-dimensional"
    )  # Reject a query vector that does not match the persisted corpus embedding dimension.
results = {}  # Keep rule and permit retrieval separate for the downstream prompt builder.
for kind in ("rule", "permit"):  # Fetch separate rule and permit context for a downstream answer prompt.
    results[kind] = collection.query(
        query_embeddings=embeddings,
        n_results=2,  # Request two matches per source type using the explicit vector computed with MiniLM.
        where={"type": kind},
        include=["documents", "metadatas", "distances"],
    )  # Query over HTTP using the existing index.
print(
    json.dumps(
        {
            "query": query,
            "collection": collection.name,
            "count": collection.count(),  # Display the actual query and collection identity alongside the retrieved matches.  # noqa: E501
            "matches": results,
        },
        indent=2,
    )
)  # Return context; this example makes no Gemini request.
