"""Retrieval measurements against explicitly reviewed human references."""
from __future__ import annotations
import json
import time
from pathlib import Path
from .vector_store import Retriever


def evaluate(settings, benchmark: Path):
    records = [json.loads(line) for line in benchmark.read_text().splitlines() if line.strip()]
    if not records:
        raise ValueError("Benchmark is empty")
    retriever = Retriever(settings)
    results, seen = [], set()
    try:
        for item in records:
            if item.get("reviewed") is not True or not item.get("reviewer"):
                raise ValueError("Every benchmark row requires reviewed=true and reviewer")
            if item["id"] in seen:
                raise ValueError("Benchmark IDs must be unique")
            seen.add(item["id"])
            expected = item.get("expected_chunk_ids", [])
            if not expected:
                raise ValueError("Retrieval benchmark requires nonempty expected_chunk_ids; assess abstention separately")
            present = retriever.collection.get(ids=expected)["ids"]
            if set(present) != set(expected):
                raise ValueError("Expected chunk IDs are absent from the active corpus; review the benchmark version")
            start = time.perf_counter()
            hits = retriever.search(item["query"], item.get("top_k_rules", 5), item.get("top_k_permits", 3))
            found = {h.chunk_id for h in hits}
            overlap = len(set(expected) & found)
            results.append({"id": item["id"], "hit": bool(overlap),
                            "required_evidence_recall": overlap / len(set(expected)),
                            "expected_chunk_ids": expected, "retrieved_chunk_ids": [h.chunk_id for h in hits],
                            "latency_ms": round((time.perf_counter()-start)*1000, 3)})
    finally:
        retriever.embedder.close()
    return {"evaluation": "retrieval_only", "count": len(results),
            "hit_rate": sum(r["hit"] for r in results)/len(results),
            "mean_required_evidence_recall": sum(r["required_evidence_recall"] for r in results)/len(results),
            "index": retriever.manifest, "results": results,
            "limits": ["No Gemini quality, legal applicability, unsupported-claim rate, or abstention accuracy measured.",
                       "Reviewed references must be created independently from source documents."]}
