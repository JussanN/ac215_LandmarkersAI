# RAG handoff for Nick and the shared v3 branch

## What this increment delivers

The established RAG service uses embedded Chroma, with a persisted index on the
service filesystem. Its application API listens on container port **8001**.
There is no separate Chroma HTTP server in this tested configuration.

The earlier `f165eece70635e26622b039aadd7a2d59bae8e46` increment verified a
GCS-restored index and a real local HTTP/Gemini request. Its temporary test
container was removed. It was not a continuously running remote deployment.
This handoff adds persistent local startup, new-bucket publication and consumer
restoration, exact API checks, and a scoped integration into current v3.

| Item | Selected value |
| --- | --- |
| Shared GCP project | `apcomp-215-508000` |
| New artifact prefix | `gs://landmarkersai/rag-indexes` |
| Data version | `data-2026-10-26_v3` |
| Index build | `rag-20261101-174719-62c46847` |
| Chroma library | `1.5.9` |
| Embedding model | `all-MiniLM-L6-v2`, 384 dimensions |
| Corpus | First 20,000 permits in CSV order; 1,127 rule chunks; 21,127 records total |
| Snapshot SHA-256 | `592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56` |
| RAG API | `GET /health`, `POST /query` |
| Internal container port | `8001` |
| Default local host binding | `127.0.0.1:18001` |

The source pointers matched the uploaded v3 snapshot. The integration helper
checks the actual fetched branch again before applying changes. A bucket move
alone does not require re-embedding these unchanged inputs.

## API contract

POST `/query` accepts:

```json
{
  "query": "Describe the proposed window repairs.",
  "property_context": {},
  "prediction": {}
}
```

Empty context/prediction objects are appropriate for an explicitly labelled
RAG-only smoke check. The real orchestrator supplies resolved property data
and its actual CatBoost prediction. Do not invent a probability for a test.

The current route performs **both retrieval and Gemini synthesis**. Its success
response contains `retrieved_rules` (string), `retrieved_permits` (string),
`report` (string), and `index` (artifact identity/count). `listen_port` and
`sender_port` are diagnostics; the sender port is not the service address.

The caller must check HTTP status. Invalid requests return 400, unavailable
index/retrieval returns 503, and failed Gemini generation returns 502. A report
string alone is not sufficient evidence of success. The original v3 orchestrator
can turn a downstream failure into HTTP 200; its owner should preserve genuine
downstream failures when recording the complete `/analyze` result.

Expected readiness identity:

```json
{
  "status": "ok",
  "service": "rag_service",
  "collection": "nyc_landmarks",
  "count": 21127,
  "data_version": "data-2026-10-26_v3",
  "index_build_id": "rag-20261101-174719-62c46847"
}
```

## Network addresses depend on the caller

| Caller | Address and prerequisite |
| --- | --- |
| Python/curl on the Docker host | `http://127.0.0.1:18001/query`, or the chosen host port |
| Caller attached to the standalone helper's network | `http://rag_handoff:8001/query`; use `RAG_SERVICE_HOST=rag_handoff` and `RAG_SERVICE_PORT=8001` |
| Existing v3 orchestrator using the generated Compose override | `http://rag_service:8001/query`; keep its existing host/port settings |
| Nick on another laptop | Run the same version and restore the shared artifact on Nick's Docker host |
| A remote/Cloud Run caller | Use an actually deployed, authenticated HTTPS service URL and its tested configuration |

Liam's `127.0.0.1` is not reachable from Nick's laptop or Cloud Run. A port number
does not establish a remote endpoint. Chroma's embedded storage directory is
not a URL, and a `gs://.../chroma.tar.gz` artifact is not a query endpoint.

## First startup on a checkout with these tools

Use existing user ADC with access to the shared bucket and Gemini. The helper
mounts that file read-only for local Docker; it never copies credentials into an
image or repository. It does not create a billing account or a service-account
key. A future cloud deployment uses its attached runtime service account.

```bash
python3 scripts/rag_handoff.py init # Prepare ignored local state; no cloud request yet.
python3 scripts/rag_handoff.py build # Build the existing locked RAG image.
```

Optional `init` settings include `--host-port 18002`, `--adc-file /path/to/adc.json`,
and `--cache-dir /path/to/your/cache`. The existing tested generation defaults
are retained; set `GCP_LOCATION` and `GENERATIVE_MODEL` before the first init if
the team selected different settings. Do not silently change these mid-test.

## Producer: migrate the completed snapshot

Liam can publish from the retained original producer directory:

```bash
python3 scripts/rag_handoff.py publish # Copy the verified publication inputs, upload to landmarkersai, and verify the remote snapshot.
```

The helper copies only `index/manifest.json`, `snapshot.json`, and `chroma.tar.gz`
into its own ignored workspace before publishing. Original old-bucket receipts
and historical evidence remain unchanged. Create-only uploads preserve existing
different objects. The new external manifest records the destination snapshot
URI and generation; copying the old external manifest unchanged would be wrong.

No embeddings are regenerated. The archived index's historical source metadata
is preserved because it describes the original build. New publication/restore
evidence describes its new storage location.

## Consumer: restore and serve independently

After Liam's publication, he can use the saved exact manifest identity:

```bash
python3 scripts/rag_handoff.py restore # Download a fresh consumer and verify counts plus the saved query IDs.
python3 scripts/rag_handoff.py start # Leave the local HTTP service running after this command returns.
python3 scripts/rag_handoff.py check --generate # Make one real RAG/Gemini request and retain evidence.
```

Nick needs no producer directory. After fetching the handed-off code, he uses
the manifest URI and generation from the committed `handoff.json`:

```bash
python3 scripts/rag_handoff.py restore --manifest-uri "$RAG_MANIFEST_URI" --manifest-generation "$RAG_MANIFEST_GENERATION" # Restore precisely the version Liam verified.
python3 scripts/rag_handoff.py start # Start Nick's own local RAG API.
python3 scripts/rag_handoff.py check # Check readiness without generating another answer.
```

Omitting `--manifest-generation` resolves the manifest generation once and pins
the download; the resulting receipt records it. Prefer the handed-off generation
when it is available. Every restore uses a new consumer directory. Do not run
two Chroma processes against the same local consumer directory.

## Connect the existing v3 orchestrator

The optional Compose helper retains the root architecture and overrides only
`rag_service` with the selected image, independent restored index, port, and ADC
mount. It removes inherited `.env`/service-account-key mounts from that service.
It requires Docker Compose 2.24.4 or newer for `!reset`/`!override` semantics.

```bash
python3 scripts/rag_handoff_compose.py start # Stop this helper's standalone reader, then start only the selected v3 rag_service.
python3 scripts/rag_handoff_compose.py check --generate # Verify the actual Compose service with one real query.
```

The generated override is `var/rag-handoff/compose.rag.yml`; it is local runtime
configuration and remains outside Git. Other root services are not started or
modified by this helper. It refuses an ambiguous `rag_service` alias belonging
to another Compose project instead of silently sending requests to either one.

Nick's existing v3 orchestrator uses `RAG_SERVICE_HOST=rag_service` and
`RAG_SERVICE_PORT=8001`. Once his actual orchestrator container is running on
the common network, test from it:

```bash
python3 scripts/check_rag_peer.py --container orchestrator # Read the caller container's configured RAG host/port and verify the expected index.
python3 scripts/check_rag_peer.py --container orchestrator --generate # Optionally send one real RAG-only request from that caller container.
```

Replace `orchestrator` with the actual container name if different. The peer
probe records the boundary it tested. It does not run the complete application
or prove that model inference and property resolution are connected.

For a standalone handoff instead, use `rag_handoff.py attach --container NAME`
and configure that container's RAG host as `rag_handoff`. Attachment alone does
not change a running process's environment. Recreate the caller with the intended
configuration and reattach if needed. Prefer the Compose helper for the existing
v3 host/port convention.

## Evidence and remaining integration

```bash
python3 scripts/collect_rag_handoff.py --repo "$PWD" # Collect only consistent new-bucket restore, database and successful HTTP records.
```

The collector creates a new directory under
`docs/evidence/milestone3/rag-handoff/`. It will not convert a readiness-only
check into a successful Gemini result. It records the tested source hashes and
local Docker image identity; the eventual Git commit must be reported separately.

After the RAG contribution is reviewed, the remaining application check is a
real `/analyze` request using the agreed property resolver, model prediction,
RAG service, credentials, and shared artifacts. Save the actual request/response
and service logs. This bundle does not assert that a local RAG test established
Cloud Run deployment, a Vertex endpoint connection, or answer quality.

The previous v3 orchestrator loads a local model through `get_predictor()`.
If the final design uses Vertex online prediction, its owner must connect the
selected endpoint and preserve the expected prediction fields. Do not claim
that changing the RAG port implements that model-endpoint connection.

## What each helper is responsible for

| File | Responsibility |
| --- | --- |
| `scripts/rag_handoff.py` | Check identities; publish the existing snapshot; restore a fresh consumer; manage only its owned local image/container/network |
| `scripts/rag_handoff_compose.py` | Apply the selected runtime to v3's existing RAG service through a local Compose override |
| `scripts/check_rag_serving.py` | Existing real HTTP readiness and one-request generation check |
| `scripts/check_rag_peer.py` | Test the RAG boundary from Nick's actual caller container |
| `scripts/collect_rag_handoff.py` | Collect consistent small evidence records and a machine-readable API/artifact handoff |
| `scripts/prepare_rag_v3.py` | Fetch v3, compare source pointers, apply only RAG changes in a separate worktree, and preserve conflicts for review |

## Stop the service deliberately

For standalone mode:

```bash
python3 scripts/rag_handoff.py stop # Remove only this checkout's owned standalone service container.
```

After switching to Compose mode:

```bash
docker compose -f docker-compose.yml -f var/rag-handoff/compose.rag.yml stop rag_service # Stop only the Compose RAG service; retain its consumer and evidence.
```

Do not use the standalone stop command to infer that a Compose service stopped.
Neither stop operation deletes the published artifact or removes any cloud service.
