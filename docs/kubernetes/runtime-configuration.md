# Stage 2 Kubernetes runtime contract

Set `LANDMARKERS_DEPLOYMENT=kubernetes` in Desk, orchestrator, and RAG. This selects strict configuration and artifact readiness checks; local Compose retains its existing defaults. The Stage 3 Kustomize base supplies these values and the kind overlay adds local ADC mounts. The reviewed release source is `deployment/releases/production/release-lock.yaml` with its adjacent SHA-256 and classifier schema. The generated GKE bundle pins four image digests to those inputs. Do not put credentials in a ConfigMap or image.

| Workload | Required Kubernetes configuration | Probe paths |
| --- | --- | --- |
| Research Desk | `DESK_MODE=live`, `DESK_ANALYZE_URL=http://orchestrator:8080/analyze`, `GOOGLE_CLOUD_PROJECT`, selected Desk Gemini model/location variables | `/livez`, `/readyz` on 18100 |
| Orchestrator | `PROPERTY_RESOLVER_URL=http://property-resolver:8000/resolve`, `RAG_SERVICE_URL=http://rag-service:8001/query`, `ENDPOINT_NAME`, `GOOGLE_CLOUD_PROJECT`, `VERTEX_LOCATION`, `GCS_MODEL_BUCKET`, `GCS_DATASET_PREFIX`, `LANDMARKERS_CLASSIFIER_SCHEMA`, `LANDMARKERS_CLASSIFIER_SCHEMA_SHA256` | `/livez`, `/readyz` on 8080 |
| Property resolver | `PORT=8000`; no Google identity unless the implementation acquires a Google dependency | `/livez`, `/readyz` on 8000 |
| RAG | `GCP_PROJECT`, `GCP_LOCATION`, `GENERATIVE_MODEL`, `RAG_MANIFEST_URI`, `RAG_MANIFEST_GENERATION`, `RAG_EXPECTED_INDEX_BUILD_ID`, `RAG_EXPECTED_SNAPSHOT_SHA256`, `CHROMA_REQUIRE_HTTP=0`, `PORT=8001`; run `/bin/sh /app/rag_service/start-cloud-run.sh` | `/livez`, `/readyz` on 8001; allow at least 120 seconds for restore |

The orchestrator's schema file must come from `python3 scripts/ms4-desk/classifier_schema.py --refresh` and be mounted read-only. Readiness hashes and decodes it against the release digest. The RAG entrypoint restores the generation-pinned manifest and checks the downloaded snapshot checksum. RAG readiness checks the restored receipt, index build ID, manifest identity, snapshot checksum, collection, and record count. A wrong or missing artifact returns 503. Process liveness does not depend on cloud calls or the restored index.

The RAG image runs as UID/GID 10001 with a writable `/tmp/rag-home` and model cache. Give its pod enough ephemeral storage for the archive, extracted index, and cache. GKE uses Workload Identity for Gemini, Vertex, and GCS. Local Compose mounts the operator's ADC file and overrides the RAG UID to read that file; this override is only for local use.

Keep one Desk worker and one pod. Its result store and signing key are process-local: after a restart, an old result returns HTTP 404 with `Run the analysis again`, and a new analysis succeeds. Set the resolver's initial replica count to one and scale it for the demonstration.
