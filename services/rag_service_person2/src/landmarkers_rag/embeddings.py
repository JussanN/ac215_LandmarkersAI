"""Explicit embedding ownership: Chroma never downloads a default model."""
from __future__ import annotations

import hashlib
import math
import os
import re
import sqlite3
from pathlib import Path

from .config import Settings


class ProviderError(RuntimeError):
    pass


def google_client(settings: Settings, *, embedding: bool = False):
    from google import genai
    from google.genai import types

    options = types.HttpOptions(timeout=settings.timeout_ms,
                                retry_options=types.HttpRetryOptions(attempts=3))
    if settings.google_api_mode == "vertex":
        if not settings.gcp_project:
            raise ProviderError("Set GCP_PROJECT for Vertex mode and configure application default credentials")
        return genai.Client(vertexai=True, project=settings.gcp_project,
                            location=settings.embedding_location if embedding else settings.gcp_location,
                            http_options=options)
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise ProviderError("Set GEMINI_API_KEY, or use GOOGLE_API_MODE=vertex with ADC")
    return genai.Client(api_key=key, vertexai=False, http_options=options)


def normalize(values, dimensions: int) -> list[float]:
    vector = [float(v) for v in values]
    if len(vector) != dimensions or not all(math.isfinite(v) for v in vector):
        raise ProviderError("Embedding dimension or finite-value check failed")
    norm = math.sqrt(sum(v * v for v in vector))
    if not norm:
        raise ProviderError("Embedding has zero norm")
    return [v / norm for v in vector]


class Embedder:
    def __init__(self, settings: Settings, client=None):
        self.settings = settings
        self.client = client
        # Test embeddings can NEVER share an index/cache with Gemini vectors.
        self.signature = {
            "backend": settings.embedding_backend,
            "model": settings.embedding_model if settings.embedding_backend == "gemini" else "sha256-lexical-v1",
            "dimensions": settings.embedding_dimensions,
            "normalization": "l2",
            "task_pair": "RETRIEVAL_DOCUMENT/RETRIEVAL_QUERY",
        }

    def embed(self, texts: list[str], task: str) -> list[list[float]]:
        if task not in {"RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"}:
            raise ValueError("Invalid embedding task")
        vectors = []
        for text in texts:
            if self.settings.embedding_backend == "hash":
                vector = [0.0] * self.settings.embedding_dimensions
                for token in re.findall(r"\w+", text.casefold()):
                    digest = hashlib.sha256(token.encode()).digest()
                    vector[int.from_bytes(digest[:4], "big") % len(vector)] += 1.0
                # Empty punctuation-only input is a deterministic nonsemantic test vector.
                if not any(vector):
                    vector[0] = 1.0
            else:
                from google.genai import types
                if self.client is None:
                    self.client = google_client(self.settings, embedding=True)
                # Vertex gemini-embedding-001 permits one input text per request.
                result = self.client.models.embed_content(
                    model=self.settings.embedding_model, contents=text,
                    config=types.EmbedContentConfig(task_type=task,
                                                   output_dimensionality=self.settings.embedding_dimensions),
                )
                if not result.embeddings or len(result.embeddings) != 1:
                    raise ProviderError("Provider returned an unexpected embedding count")
                item = result.embeddings[0]
                statistics = getattr(item, "statistics", None)
                if statistics and getattr(statistics, "truncated", False):
                    raise ProviderError("Embedding input was truncated; reduce chunk size")
                vector = item.values or []
            vectors.append(normalize(vector, self.settings.embedding_dimensions))
        return vectors

    def close(self):
        if self.client is not None:
            self.client.close()


class EmbeddingCache:
    """Disk cache stores vectors, model/task fingerprint and text hashes, never credentials."""
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector TEXT NOT NULL)")

    def documents(self, embedder: Embedder, texts: list[str]) -> list[list[float]]:
        import json
        result = []
        signature = json.dumps(embedder.signature, sort_keys=True)
        with sqlite3.connect(self.path) as db:
            for text in texts:
                key = hashlib.sha256((signature + '\nRETRIEVAL_DOCUMENT\n' + text).encode()).hexdigest()
                row = db.execute("SELECT vector FROM embeddings WHERE key=?", (key,)).fetchone()
                if row:
                    vector = normalize(json.loads(row[0]), embedder.settings.embedding_dimensions)
                else:
                    vector = embedder.embed([text], "RETRIEVAL_DOCUMENT")[0]
                    db.execute("INSERT OR REPLACE INTO embeddings VALUES (?, ?)", (key, json.dumps(vector)))
                    # Cache each successful paid call even when a later call fails.
                    db.commit()
                result.append(vector)
        return result
