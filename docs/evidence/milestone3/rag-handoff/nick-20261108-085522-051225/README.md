# New-bucket RAG handoff for Nick

Status: **new-bucket restore, database query, direct HTTP query and Gemini passed locally**.

Data version: `data-2026-10-26_v3`. Build: `rag-20261101-174719-62c46847`.
Counts: 1,127 rule chunks + 20,000 permit records = 21,127.
Manifest: `gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json`.
Manifest generation: `1794127841762576`.
Snapshot SHA-256: `592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56`.

The existing embeddings were reused. The archive is byte-identical; destination
object generations and the external publication manifest are specific to the new bucket.

The application API is GET `/health` and POST `/query` on internal port **8001**.
POST `/query` includes both retrieval and Gemini synthesis. Embedded Chroma has
no separate network port. A local host URL is not reachable from Nick's computer.

This check used no real CatBoost prediction. It establishes the RAG boundary,
not complete `/analyze` integration, deployed Cloud Run access, or answer accuracy.
See `docs/M3_RAG_NICK_HANDOFF.md` for startup, networking, and Nick's next check.

`handoff.json` records the tested source hashes and local image identity. Report
the eventual evidence commit separately; it does not exist at collection time.
Only selected JSON evidence is committed. Runtime databases, archives, credentials,
model caches, and logs remain under ignored runtime directories.
