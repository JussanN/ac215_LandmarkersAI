"""Open the versioned index locally or through the explicitly selected Chroma server."""

import atexit  # Close the cached HTTP client when the application process exits.
import os  # Read the selected Chroma mode and connection settings.
from pathlib import Path  # Read an optional short-lived ID token from a mounted file.
from threading import RLock  # Serialize replacement of the process's HTTP connection.
from urllib.parse import urlsplit  # Require a clean host and an HTTPS Cloud Run audience.
from src.config import (
    CHROMA_DB_DIR,
    COLLECTION_NAME,
    DEFAULT_TOP_K,
)  # Preserve the existing collection and local builder settings.

_HTTP_CLIENT = None  # Retain at most one HTTP SDK client in this process.
_HTTP_KEY = None  # Remember the connection and credentials used by that client; never log this value.
_HTTP_LOCK = RLock()  # Protect client construction and replacement from concurrent callers.


def close_chroma_http_client():  # Release the SDK system cache and its HTTP connection pool.
    global _HTTP_CLIENT, _HTTP_KEY  # Update the process-wide client selection.
    with _HTTP_LOCK:  # Avoid replacing a client while another caller is constructing it.
        if _HTTP_CLIENT is not None:  # Skip cleanup when no HTTP client was opened.
            _HTTP_CLIENT.close()  # Use the public Chroma 1.5.9 cleanup method.
        _HTTP_CLIENT, _HTTP_KEY = None, None  # Remove both the connection and its in-memory token key.


atexit.register(close_chroma_http_client)  # Clean up without changing the explicit indexing workflow.


def _http_selection():  # Validate connection settings before opening any local or remote database.
    host = os.getenv("CHROMA_SERVER_HOST", "").strip()  # A hostname selects the HTTP implementation.
    if not host:  # Preserve embedded mode only when the caller permits it.
        if (
            os.getenv("CHROMA_REQUIRE_HTTP") == "1"
        ):  # The new server handoff must never fall back to an embedded database.
            raise RuntimeError(
                "CHROMA_REQUIRE_HTTP=1 requires CHROMA_SERVER_HOST"
            )  # Explain the missing integration setting.
        return None  # Keep the earlier explicit builder and local serving mode available.
    if (
        any(character in host for character in "/?#@") or "://" in host
    ):  # Keep schemes, paths, credentials, and query strings out of the host field.
        raise ValueError(
            "CHROMA_SERVER_HOST must be a hostname; configure SSL and port separately"
        )  # Avoid confusing a URL with a Chroma hostname.
    port = int(os.getenv("CHROMA_SERVER_PORT", "8000"))  # Use the server's internal port unless explicitly configured.
    if not 1 <= port <= 65535:  # Require a valid TCP port.
        raise ValueError("CHROMA_SERVER_PORT must be between 1 and 65535")  # Reject unusable connection configuration.
    ssl_value = os.getenv("CHROMA_SERVER_SSL", "0")  # Local Docker uses HTTP; a deployed HTTPS service uses SSL.
    if ssl_value not in ("0", "1"):  # Reject ambiguous truthy strings such as 'false'.
        raise ValueError("CHROMA_SERVER_SSL must be 0 or 1")  # Keep TLS selection explicit.
    ssl = ssl_value == "1"  # Convert the documented setting to the SDK's Boolean parameter.
    token_file = os.getenv("CHROMA_ID_TOKEN_FILE", "").strip()  # A local developer may mount a short-lived token file.
    audience = os.getenv(
        "CHROMA_ID_TOKEN_AUDIENCE", ""
    ).strip()  # A deployed service account may mint an audience-bound ID token.
    if token_file and audience:  # Require one clear credential source.
        raise ValueError(
            "Choose CHROMA_ID_TOKEN_FILE or CHROMA_ID_TOKEN_AUDIENCE, not both"
        )  # Avoid silently selecting the wrong identity.
    if (token_file or audience) and not ssl:  # Never send a bearer token through a plaintext connection.
        raise ValueError(
            "Authenticated Chroma connections require CHROMA_SERVER_SSL=1"
        )  # Keep optional Cloud Run authentication on HTTPS.
    headers = {}  # Plain local Docker needs no identity-token header.
    if token_file:  # Re-read the file so a refreshed token is used without restarting the application.
        token = (
            Path(token_file).read_text(encoding="utf-8").strip()
        )  # Read only the explicitly mounted credential file.
    elif audience:  # This path is intended for an attached service account or supported ID-token credentials.
        parsed = urlsplit(audience)  # Check the token's intended recipient before contacting the metadata service.
        if (
            parsed.scheme != "https"
            or parsed.hostname != host
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.path not in ("", "/")
        ):  # Bind the audience to this HTTPS service origin.
            raise ValueError(
                "CHROMA_ID_TOKEN_AUDIENCE must be the HTTPS origin matching CHROMA_SERVER_HOST"
            )  # Prevent an accidental audience/host mismatch.
        from google.auth.transport.requests import Request  # Load cloud authentication only for a cloud connection.
        from google.oauth2.id_token import (
            fetch_id_token,
        )  # Obtain a fresh audience-bound token from supported runtime credentials.

        token = fetch_id_token(
            Request(), audience
        )  # User ADC may not support this; local users should use the token-file option.
    else:  # The local unauthenticated Docker network needs no bearer token.
        token = ""  # Keep the no-auth mode explicit.
    if token_file or audience:  # Validate credentials without including their value in an error or log.
        if not token or "\n" in token or "\r" in token:  # Reject empty credentials and header-injection characters.
            raise ValueError(
                "The configured Chroma ID token is empty or malformed"
            )  # Report only the failure category.
        headers["Authorization"] = "Bearer " + token  # Authenticate requests to a private Cloud Run service.
    return host, port, ssl, headers  # Pass the validated connection settings to one shared client factory.


def get_chroma_client():  # Open the selected SDK implementation without creating any collection.
    global _HTTP_CLIENT, _HTTP_KEY  # Keep the HTTP connection cache bounded.
    selection = _http_selection()  # Check strict HTTP configuration before a possible embedded fallback.
    import chromadb  # Keep imports lightweight for command parsing and unit tests.

    if selection is None:  # The explicit local workflow still uses its selected persisted directory.
        return chromadb.PersistentClient(path=str(CHROMA_DB_DIR))  # Preserve the previous local client behavior.
    if (
        chromadb.__version__ != "1.5.9"
    ):  # Keep the HTTP client compatible with the verified snapshot and server release.
        raise RuntimeError(
            "This RAG HTTP handoff requires chromadb==1.5.9"
        )  # Ask callers to use the pinned service environment.
    host, port, ssl, headers = selection  # Use the validated HTTP-only configuration.
    key = (
        host,
        port,
        ssl,
        tuple(sorted(headers.items())),
    )  # Credential changes require a replacement client; this key remains private.
    with _HTTP_LOCK:  # Prevent concurrent duplicate SDK systems for the same connection.
        if _HTTP_CLIENT is None or key != _HTTP_KEY:  # Refresh the connection when its target or ID token changes.
            close_chroma_http_client()  # Release the previous SDK system before creating another one.
            _HTTP_CLIENT = chromadb.HttpClient(
                host=host, port=port, ssl=ssl, headers=headers or None
            )  # Connect to the actual Chroma HTTP API.
            _HTTP_KEY = key  # Retain the settings only after construction succeeds.
        return _HTTP_CLIENT  # Reuse the live connection rather than growing the SDK system cache per request.


def get_chroma_collection(
    require_existing=None,
):  # Preserve explicit indexing while requiring an existing index for serving.
    """Return the selected collection, using MiniLM for queries against the shared HTTP index."""
    required = (
        os.environ.get("RAG_REQUIRE_INDEX") == "1" if require_existing is None else require_existing
    )  # Honor the existing strict-serving flag.
    host = os.getenv("CHROMA_SERVER_HOST", "").strip()  # Determine whether local-file checks are applicable.
    if (
        not host and os.getenv("CHROMA_REQUIRE_HTTP") == "1"
    ):  # Reject a missing server before inspecting or creating local files.
        raise RuntimeError(
            "CHROMA_REQUIRE_HTTP=1 requires CHROMA_SERVER_HOST"
        )  # Keep the server integration fail-closed.
    if (
        not host and required and not (CHROMA_DB_DIR / "chroma.sqlite3").is_file()
    ):  # Preserve the missing-local-index safeguard.
        raise RuntimeError(
            "Restore or select a completed RAG index before starting rag_service"
        )  # Never create an empty database while serving.
    client = get_chroma_client()  # Use the selected local or HTTP client after the prerequisites pass.
    arguments = {"name": COLLECTION_NAME}  # Always address the team's existing collection.
    if host:  # The shared snapshot was built with this exact embedding family.
        from chromadb.api.types import (
            DefaultEmbeddingFunction,
        )  # In pinned Chroma 1.5.9 this delegates to ONNX all-MiniLM-L6-v2.

        arguments["embedding_function"] = (
            DefaultEmbeddingFunction()
        )  # Preserve the stored 'default' function name and compatible 384-dimensional query vectors.
    if required or host:  # HTTP serving must not manufacture a missing collection.
        collection = client.get_collection(**arguments)  # Fail if the expected server-side collection does not exist.
        if host:  # Reject a server collection configured for another embedding family.
            embedding = (
                collection.configuration_json.get("embedding_function") or {}
            )  # Read the server's public embedding configuration.
            if embedding.get("name") not in (
                None,
                "default",
                "onnx_mini_lm_l6_v2",
            ):  # Permit the two names for this snapshot's MiniLM implementation.
                raise RuntimeError(
                    "The HTTP collection uses an incompatible embedding function"
                )  # Do not silently query another embedding space.
        if collection.count() <= 0:  # Require indexed records before treating the service as usable.
            raise RuntimeError(
                "The selected RAG collection is empty"
            )  # Surface an empty database instead of returning a healthy service.
        return collection  # Return the existing nonempty collection.
    return client.get_or_create_collection(**arguments)  # Keep the explicit local ingestion workflow compatible.


def retrieve_context(query: str, top_k: int = DEFAULT_TOP_K):  # Retain the previous helper used by optional callers.
    """Query the selected collection and return rule and permit text separately."""
    collection = get_chroma_collection()  # Reuse the same mode and embedding configuration as serving.
    results = collection.query(
        query_texts=[query], n_results=top_k
    )  # Retrieve the requested number of similar documents.
    documents = results.get("documents", [[]])[0]  # Unpack the first query's documents.
    metadatas = results.get("metadatas", [[]])[0]  # Unpack the corresponding source metadata.
    rules, permits = [], []  # Keep the two documented context categories separate.
    for document, metadata in zip(documents, metadatas):  # Process each matched document with its metadata.
        destination = (
            permits if (metadata or {}).get("type", "rule") == "permit" else rules
        )  # Preserve the previous source-type behavior.
        destination.append(document)  # Retain the actual retrieved content.
    return "\n\n".join(rules), "\n\n".join(permits)  # Preserve the existing tuple response contract.
