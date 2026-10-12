"""Immutable Chroma snapshots activated only after a complete index build."""
from __future__ import annotations
import hashlib
import json
from chromadb.errors import NotFoundError
from pathlib import Path
from uuid import uuid4

from .config import Settings
from .corpus import atomic_json, load_corpus
from .embeddings import Embedder, EmbeddingCache
from .schemas import Chunk, Evidence


class IndexErrorBase(RuntimeError):
    pass


def chroma_client(settings: Settings):
    import chromadb
    if settings.chroma_host:
        return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port,
                                   ssl=settings.chroma_ssl)
    return chromadb.PersistentClient(path=str(settings.data_dir / "chroma"))


def index_corpus(settings: Settings, corpus_path: Path | None = None, embedder=None, client=None):
    corpus_path = corpus_path or settings.data_dir / "corpus.jsonl"
    chunks = load_corpus(corpus_path)
    if any(c.is_fixture for c in chunks) and not settings.allow_fixture:
        raise ValueError("Fixture corpus refused: ALLOW_FIXTURE=true is required for the offline demo")
    embedder = embedder or Embedder(settings)
    client = client or chroma_client(settings)
    corpus_sha = hashlib.sha256(corpus_path.read_bytes()).hexdigest()
    fingerprint = hashlib.sha256(json.dumps({"corpus": corpus_sha, "embedding": embedder.signature}, sort_keys=True).encode()).hexdigest()
    active_path = settings.data_dir / "active_index.json"
    if active_path.exists():
        current = json.loads(active_path.read_text())
        if current.get("fingerprint") == fingerprint:
            try:
                collection = client.get_collection(current["collection"], embedding_function=None)
            except NotFoundError:
                collection = None
            if collection is not None and collection.count() == len(chunks) and (collection.metadata or {}).get("fingerprint") == fingerprint:
                return {**current, "reused": True}
    # Unique staging collection: a failed/interrupted reindex cannot corrupt the active one.
    name = f"lpc-p2-{fingerprint[:12]}-{uuid4().hex[:8]}"
    collection = client.create_collection(name=name, embedding_function=None,
                                          configuration={"hnsw": {"space": "cosine"}},
                                          metadata={"fingerprint": fingerprint, "corpus_sha256": corpus_sha})
    cache = EmbeddingCache(settings.data_dir / "embedding_cache.sqlite3")
    for start in range(0, len(chunks), 64):
        batch = chunks[start:start+64]
        texts = [c.text for c in batch]
        vectors = cache.documents(embedder, texts)
        collection.upsert(ids=[c.chunk_id for c in batch], documents=texts, embeddings=vectors,
                          metadatas=[{"kind": c.kind, "chunk_json": c.model_dump_json()} for c in batch])
    if collection.count() != len(chunks):
        raise IndexErrorBase("Incomplete index; the previous active snapshot was kept")
    manifest = {"schema_version": "1.0", "collection": name, "fingerprint": fingerprint,
                "corpus_sha256": corpus_sha, "embedding": embedder.signature, "counts": {
                    "rule": sum(c.kind == "rule" for c in chunks),
                    "permit": sum(c.kind == "permit" for c in chunks)},
                "is_fixture": any(c.is_fixture for c in chunks),
                "source_versions": sorted({c.source_id + ":" + c.source_sha256 for c in chunks})}
    atomic_json(active_path, manifest)
    return {**manifest, "reused": False}


class Retriever:
    def __init__(self, settings: Settings, embedder=None, client=None):
        self.settings = settings
        self.embedder = embedder or Embedder(settings)
        path = settings.data_dir / "active_index.json"
        if not path.exists():
            raise IndexErrorBase("No active index; run prepare then index")
        self.manifest = json.loads(path.read_text())
        if self.manifest["embedding"] != self.embedder.signature:
            raise IndexErrorBase("Embedding configuration differs from the active index; reindex first")
        if self.manifest["is_fixture"] and not settings.allow_fixture:
            raise IndexErrorBase("Fixture index refused in live mode")
        client = client or chroma_client(settings)
        self.collection = client.get_collection(self.manifest["collection"], embedding_function=None)
        if (self.collection.metadata or {}).get("fingerprint") != self.manifest["fingerprint"]:
            raise IndexErrorBase("Index metadata mismatch")
        if self.collection.count() != sum(self.manifest["counts"].values()):
            raise IndexErrorBase("Index count mismatch; rebuild before querying")

    def search(self, query: str, top_k_rules: int = 5, top_k_permits: int = 3) -> list[Evidence]:
        if not query.strip() or not 1 <= top_k_rules <= 10 or not 0 <= top_k_permits <= 10:
            raise ValueError("Invalid retrieval query or top-k")
        vector = self.embedder.embed([query], "RETRIEVAL_QUERY")[0]
        hits = []
        for kind, k in (("rule", top_k_rules), ("permit", top_k_permits)):
            count = self.manifest["counts"][kind]
            if not count or not k:
                continue
            result = self.collection.query(query_embeddings=[vector], n_results=min(k, count),
                                           where={"kind": kind}, include=["metadatas", "distances"])
            for rank, (meta, distance) in enumerate(zip(result["metadatas"][0], result["distances"][0]), 1):
                chunk = Chunk.model_validate_json(meta["chunk_json"])
                hits.append(Evidence(**chunk.model_dump(), rank=rank, score=round(1-float(distance), 6),
                                     score_type="cosine_similarity_not_probability"))
        return hits
