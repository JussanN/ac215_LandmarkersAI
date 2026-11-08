# RAG serving run serve-20261104-051029

Status: **RAG_SERVING_SMOKE_PASSED**.

Data version: `data-2026-10-26_v3`.

Index build: `rag-20261101-174719-62c46847`.

Consumer restoration: **passed**. The manifest and snapshot object identities are in `restore-receipt.json`.

Independent database verification: **passed**. Actual measured counts: {"permit": 20000, "rule": 1127, "total": 21127}.

Verification query: "window repairs". Returned IDs: {"permit": ["permit_3735"], "rule": ["rule_368"]}.

Direct RAG readiness and request: **HTTP 200**. The responses identify the same restored data version, build, collection, and count. The request returned nonempty rule context, permit context, and report text.

Check endpoint: `http://127.0.0.1:18001`. Check timestamp: `2026-11-04T05:17:37.282074+00:00`.

## Code identity and Git state

Checkout commit when tested: `17f81be306e88b99c7c1bd5a8708794302438955`.

Working tree: **modified during the test**. The four current implementation files match the SHA-256 values recorded in `serving-check.json`.

Those hashes identify checkout files measured by the check script; they are not a container-image digest. The eventual commit containing this increment and evidence must be reported separately. Collecting these records does not change the historical checkout commit or turn uncommitted test code into an already-tested clean Git commit.

## Evidence scope

This establishes independent consumer restoration, a successful database/count/query check, and one successful direct RAG HTTP request with retrieved context and report text. It does not establish retrieval relevance, answer accuracy, CatBoost prediction correctness, the orchestrator's `/analyze` integration, or Cloud Run deployment.

Only six small JSON records and this README are included. The database, archive, service log, environment settings, and credentials remain outside this evidence folder.
