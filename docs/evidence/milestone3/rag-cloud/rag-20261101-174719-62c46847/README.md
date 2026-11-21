# RAG run rag-20261101-174719-62c46847

Data version: `data-2026-10-26_v3`.

Local build/restore: **passed**.

Shared GCS publication: **passed**.

GCS download/restore: **passed**.

Measured counts: {"permit": 20000, "rule": 1127, "total": 21127}.

Permit selection: first records in the selected CSV order; cap 20000.

Embedding: all-MiniLM-L6-v2, 384 dimensions.

Snapshot SHA-256: `592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56`.

These checks demonstrate versioned input retrieval and artifact persistence/handoff. They do not measure retrieval relevance, Gemini answer quality, Vertex training, or Cloud Run deployment. See `docs/M3_RAG_CLOUD.md` for commands and field explanations.

Only the small JSON records are copied here; source PDF/CSV, Chroma files, archives, cache, credentials, and logs stay outside Git. Code identity is recorded by implementation hashes in the index manifest; report the eventual Git commit separately.
