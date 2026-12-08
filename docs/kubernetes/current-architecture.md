# Current application architecture and Kubernetes target (2026-12-01)

## Serving path

The active browser entry point is Research Desk; `services/ui` is retired. In local Compose the browser reaches `http://127.0.0.1:18100/`. Desk sends `POST /api/analyze` to the orchestrator's `POST /analyze`. The orchestrator calls property resolver `POST /resolve` (NYC GeoSearch), the existing Vertex AI prediction endpoint, and RAG `POST /query` (Chroma retrieval plus Gemini report generation). Desk saves the analysis and serves `GET /api/results/{analysis_id}` and `POST /api/chat`; chat uses Gemini through its research roles. The browser also uses `GET /api/config`, `/chat-window`, `/api/examples`, and static `/assets/*`.

| Component | Compose name and internal port | Local host port | State / external dependency |
| --- | --- | --- | --- |
| Research Desk | `research-desk:18100` | 18100 | Process-local `ResultStore` (128 results, 30-minute TTL, 32 turns per result), process-random HMAC signing key; orchestrator and Gemini |
| Orchestrator | `orchestrator:8080` | 18080 | Lazy Vertex client; resolver, Vertex, RAG; schema file mounted read-only |
| Property resolver | `property_resolver:8000` | 18000 | Stateless; public NYC GeoSearch API |
| RAG | `rag_service:8001` | 18001 | Compose uses embedded Chroma restored at startup; GCS snapshot and Gemini; embedding cache volume |

Compose routes are `DESK_ANALYZE_URL=http://orchestrator:8080/analyze`, `PROPERTY_RESOLVER_URL=http://property_resolver:8000/resolve`, and `RAG_SERVICE_URL=http://rag_service:8001/query`. Health routes are Desk `/api/config`, orchestrator `/health`, resolver `/health`, and RAG `/health`. RAG also exposes retrieval-only `POST /retrieve`. Existing Compose health does not prove all remote dependencies are usable.

The Kubernetes target is one GKE cluster with four workloads: Research Desk, orchestrator, property resolver, and RAG with embedded Chroma. Only Desk receives a public Gateway route. The other three Services remain internal. Vertex AI, Gemini, NYC GeoSearch, and the pinned GCS snapshot remain external dependencies. RAG restores that snapshot into ephemeral pod storage before it becomes Ready; a restarted RAG pod restores it again. No Chroma server, PVC, restore Job, or Desk state bucket is part of this release.

## Browser and failure contract

The browser sends an address and work description, receives an `analysis_id`, then fetches the saved result and asks follow-up questions with that ID and an optional previous turn ID. A signed, HttpOnly, SameSite=Strict cookie owns results; Desk issues it after a successful `/api/config` or `/api/analyze` bootstrap. The GKE HTTPS overlay sets `DESK_PUBLIC_HTTPS=1` so the cookie remains `Secure` when the Gateway forwards HTTP to the pod. Wrong-owner and expired result IDs are unavailable. A Desk restart also loses all process-local results and chat turns; the user must run the analysis again. Keep one Desk worker and one pod for this release. The server sets `Cache-Control: no-store` and `Referrer-Policy: no-referrer`.

The orchestrator represents prediction, retrieval, and report availability independently; it can return partial results with warnings. RAG returns HTTP 503 when its selected index is unavailable and 502 on generation failure. The Stage 1 live 17 King Street proposal returned all three components available, no warnings, and a saved result retrievable in the same session. A quick follow-up chat returned HTTP 200 with an answer. The recorded November 17 live orchestrator response also had all three components available and no warnings. November 22 live Desk PDFs show successful proposal/chat flows, but also partially completed Council answers and claims that need human verification.

## Runtime configuration to carry into Kubernetes

- Desk: `DESK_MODE=live`, `DESK_ANALYZE_URL`, `GOOGLE_CLOUD_PROJECT` or `DESK_PROJECT`, `DESK_LOCATION`, `DESK_ANALYST_MODEL`, `DESK_REVIEWER_MODEL`, `DESK_CRITIC_MODEL`, `DESK_CHAIR_MODEL`, and `DESK_CHAIR_THINKING_LEVEL`. The process-generated signing key is sufficient for one pod; a restart invalidates its result cookies along with the lost results.
- Orchestrator: `PROPERTY_RESOLVER_URL`, `RAG_SERVICE_URL`, full `ENDPOINT_NAME`, `LANDMARKERS_CLASSIFIER_SCHEMA`, Google project/location, `GCS_MODEL_BUCKET`, and `GCS_DATASET_PREFIX`. Current `aiplatform.init` hard-codes `apcomp-215-508000/us-central1`; absent URLs fall back to historical Cloud Run services. Stage 2 must require explicit Kubernetes values and validate the mounted schema before readiness.
- Resolver: `PORT`; GeoSearch is an external HTTP dependency.
- RAG: `GCP_PROJECT`, `GCP_LOCATION`, `GENERATIVE_MODEL`, `RAG_MANIFEST_URI`, `RAG_MANIFEST_GENERATION`, `CHROMA_REQUIRE_HTTP=0`, empty `CHROMA_SERVER_HOST`, `CHROMA_INDEX_MANIFEST`, `RAG_REQUIRE_INDEX=1`, and `PORT`. Use `start-cloud-run.sh` to restore and verify the pinned snapshot before serving.
- Local Compose mounts a host ADC file; GKE must use Workload Identity. Both Compose and Kubernetes use embedded Chroma for this release.

Sources: root `README.md`, both Compose files, `scripts/m4-compose.sh`, service code/READMEs, `tests/README.md`, and `.github/workflows/ci.yaml`.
