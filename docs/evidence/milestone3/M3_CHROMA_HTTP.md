# Separate Chroma HTTP serving and common-v3 handoff

## Purpose and scope

The earlier RAG build produced and verified a persisted Chroma index. A persisted directory and a GCS archive do not themselves expose a Chroma network port. This increment starts a separate Chroma server, makes the RAG application use `HttpClient`, and provides repeatable checks for Nick's integration.

The source embeddings are reused. The server restores a dedicated database copy from the pinned published archive; it does not run the ingestion pipeline or embed the corpus again. The existing RAG branch, previous publication evidence, and base Compose file remain available.

`scripts/chroma_http_stack.py` manages a separate local server and retrieval app. `scripts/chroma_http_v3.py` connects the common-v3 service contract to that server. `scripts/chroma_http_cloud.py` provides a separately selected private Cloud Run deployment. The bundle's `RUN_COMMANDS.md` contains the ordered installation and execution commands.

## Selected artifact and software

| Field | Pinned value |
|---|---|
| GCP project | `apcomp-215-508000` |
| Data version | `data-2026-10-26_v3` |
| Index build | `rag-20261101-174719-62c46847` |
| Collection | `nyc_landmarks` |
| Counts | Rules 1,127; permits 20,000; total 21,127 |
| Permit selection | First records in the selected CSV order, capped at 20,000 |
| Embedding | `all-MiniLM-L6-v2`, dimension 384 |
| Chroma package | `1.5.9` for server and direct SDK checks |
| Manifest URI | `gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json` |
| Manifest generation | `1794127841762576` |
| Snapshot generation | `1794127841479918` |
| Snapshot size | `60428230` bytes |
| Snapshot SHA-256 | `592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56` |

The source manifest and restore receipt describe the artifact. The live HTTP checks measure the running collection. Neither metadata alone nor an open TCP port establishes that the intended collection is being served.

## Runtime responsibilities

| Component | Responsibility |
|---|---|
| `src.chroma_server` | Validate pins, restore or reuse the prepared dedicated directory, then execute the Chroma server CLI. |
| Chroma server process | Own the restored database files and expose the Chroma HTTP API. |
| `src.vector_db` HTTP mode | Create the compatible client, handle configured authentication, and access the existing collection. |
| `src.app` | Provide health, retrieval-only, and combined retrieval/generation routes. |
| `src.chroma_http_check` | Measure heartbeat, package/API version information, counts, dimension, and actual embedding queries. |
| Stack/common-v3/cloud helpers | Bind runtime outcomes to explicit source, image, artifact, and caller identities; collect small evidence. |

The startup wrapper does not open a persistent database client before launching the server. Local preparation and serving are separate steps. Only the server process owns the runtime database, and the RAG application queries over HTTP. This avoids treating a shared database-directory mount as a client/server connection.

The raw Chroma API supports mutation operations by authorized callers. The workflow and examples perform retrieval, but the service is not an API-level read-only implementation. The published archive is the versioned source of truth; the local or cloud database is a dedicated mutable runtime copy.

## Local addresses and integration

| Process/path | Container address | Default Docker-host address |
|---|---|---|
| Separate Chroma | `http://chroma:8000` | `http://127.0.0.1:18000` |
| Standalone RAG app | `http://rag_http:8001` | `http://127.0.0.1:18003` |
| Common-v3 RAG app | `http://rag_service:8001` | `http://127.0.0.1:18002` |

The common-v3 helper preserves the base application's networks and service name, while adding the separate server's external Docker network to `rag_service`. It generates an ignored Compose override and starts only that service. Docker Compose 2.24.4 or newer is required for the override tags used here.

The common orchestrator can retain `RAG_SERVICE_HOST=rag_service` and `RAG_SERVICE_PORT=8001`. A caller that is not on the same network still needs an explicit reachable address. A loopback address is local to the machine/container where it is used; sending Liam's `localhost` URL to Nick does not make the server remotely available. Docker documents service-name resolution and the distinction between published host ports and container ports in its [Compose networking guide](https://docs.docker.com/compose/how-tos/networking/).

## Application contract

### Health

`GET /health` checks the live configured collection without calling Gemini. HTTP mode requires a matching producer manifest and the expected collection count. `CHROMA_REQUIRE_HTTP=1` makes missing HTTP configuration an error instead of silently switching to an embedded database.

### Retrieval only

`POST /retrieve` accepts:

```json
{
  "query": "window repairs"
}
```

A successful response contains:

| Field | Meaning |
|---|---|
| `retrieved_rules` | Retrieved rule context for a downstream prompt. |
| `retrieved_permits` | Retrieved permit context for a downstream prompt. |
| `matches.rule` / `matches.permit` | Actual source IDs, documents, metadata, and distances. |
| `index.connection_mode` | `http` for this serving configuration. |
| `index.collection` / `index.count` | Live collection identity and total count. |
| `index.data_version` / `index.index_build_id` | Selected producer artifact identity. |
| `generation_performed` | `false`. |

This route returns no generated `report`. Nick can supply its context to his separately hosted Gemini endpoint and avoid an accidental second generation call.

### Combined retrieval and generation

`POST /query` retains the existing combined workflow and returns a generated `report` with retrieval information. Use it when the caller expects RAG plus Gemini in one request. Its optional acceptance check makes a real provider request and may incur charges.

Invalid requests return a client error; collection/retrieval failures return service-unavailable errors; an upstream generation failure returns a generation error. Failed retrieval or generation is not converted into a successful fallback report. Full orchestrator `/analyze` validation remains a separate integration test.

## Direct Chroma client

Nick can call the Chroma API directly when he needs database-level retrieval. The caller must use compatible Chroma dependencies and the same embedding model. The versioned corpus was created with the default Chroma embedding function, which wraps MiniLM in this pinned version.

`scripts/nick_chroma_client.py` uses `get_collection`, explicit MiniLM query embeddings, and type-filtered queries. It does not create a collection, upload new documents, or call Gemini. Its environment settings are:

| Variable | Use |
|---|---|
| `CHROMA_REQUIRE_HTTP` | Set to `1` to require the network client. |
| `CHROMA_SERVER_HOST` | `chroma` on the attached Docker network, or the actual cloud hostname. |
| `CHROMA_SERVER_PORT` | `8000` locally; `443` for HTTPS Cloud Run. |
| `CHROMA_SERVER_SSL` | `0` locally; `1` for HTTPS. |
| `CHROMA_INDEX_MANIFEST` | Producer index-manifest file for the RAG application's identity checks. |
| `CHROMA_ID_TOKEN_FILE` | Optional protected token file for a short developer probe. |
| `CHROMA_ID_TOKEN_AUDIENCE` | Optional actual Cloud Run base URL for a deployed caller to obtain an ID token with its service credentials. |

Only one of the token-file and token-audience mechanisms should be selected. Short-lived developer tokens are not a durable deployed-service configuration. The client helper refreshes authenticated clients; caller IAM and token audience must still be correct. See Google's [service-to-service authentication documentation](https://docs.cloud.google.com/run/docs/authenticating/service-to-service).

## Verification and evidence

The staged verification sequence is:

1. Host tests and container tests validate configuration guards, restoration, serving behavior, and evidence handling.
2. The direct HTTP checker measures the selected collection, including per-type counts, stored vector dimension, and actual rule/permit query results.
3. The RAG `/retrieve` checker verifies application fields and HTTP mode without generation.
4. A real Chroma restart is followed by repeated content checks.
5. The common-v3 checker exercises the preserved `rag_service` route.
6. An optional caller probe runs inside the explicitly selected existing caller container.
7. Optional cloud checks verify the selected private service revision and perform an authenticated HTTPS query.

The local collector creates `docs/evidence/milestone3/chroma-http/server-.../`. It includes selected restore/query/restart records, a `handoff.json`, and any matching container-test/common-v3/caller/generation evidence. Container-test evidence is saved as `unit-tests.json` and its status is explicit in the handoff. Missing caller or cloud checks remain pending. Source and image changes invalidate old checkpoints rather than inheriting their pass status.

The cloud collector creates a separate `cloud-.../` folder with the actual service URL, revision, published image digest, source commit, selected manifest, and query result. It excludes credentials and token files. Its caller is the recorded developer probe; the deployed caller still needs its own check.

The collected `checkout_commit_at_collection` can precede the eventual evidence commit. Runtime source hashes identify the exact tested files. Share the new Git commit separately after committing the increment.

These checks establish serving, persistence, and request boundaries. They do not measure retrieval relevance, model accuracy, answer quality, the complete `/analyze` request, or the entirety of the course milestone.

### Version-reporting detail

The Chroma 1.5.9 Python distribution's Rust server reports `1.0.0` from its version API. The checker records that API value separately from the pinned Python package. The startup package check and image identity establish the server package used. This observed value is accepted without downgrading the runtime or claiming that the API string alone verifies the deployment.

## Optional Cloud Run configuration

The cloud helper deploys the committed image digest in `us-central1` under `apcomp-215-508000`. It uses a selected existing service account, private invocation, a minimum of zero instances, maximum of one, 2 CPUs, 2 GiB memory, and the pinned GCS manifest. These are explicit demo defaults, not a claim about all production Chroma workloads.

Cloud Run provides ephemeral local storage. A fresh instance downloads and restores the versioned archive before exposing the HTTP listener. Requests do not trigger corpus ingestion. Authorized API writes affect that runtime copy and are not a persistence plan; an instance replacement can discard them. Maximum one instance also does not remove revision rollout or replacement behavior. See the [Cloud Run container contract](https://docs.cloud.google.com/run/docs/container-contract).

The runtime service account needs object read access to the selected archive/manifest. A deployed caller needs service-level `roles/run.invoker` and a valid ID token for the actual service URL. The deployer needs permission to deploy and act as the selected runtime account. No helper grants project Owner, creates service accounts, changes bucket IAM, or chooses these identities automatically.

The cloud checker confirms anonymous access is rejected and verifies actual authenticated retrieval. The raw API still supports writes by authorized callers. After the team finishes the integration/demo window, agree on the cloud service's lifecycle and costs.

## Files and ownership of changes

`docs/M3_CHROMA_HTTP_FILES.txt` lists the exact source, configuration, test, and documentation files delivered by the increment. Runtime data, cache, operational logs, credentials, and tokens stay under ignored/runtime locations. Evidence collection copies selected small records only.

The installer applies to the existing `feature/liam-m3-rag-v3-integration-20261107` branch with reviewed ancestor `306b0302572315891ff2234dfa8f680613a12723`. It checks source hashes, preserves differing edits, and creates a backup reference. A later push updates the existing PR into `milestone3-stage3-v3`; the team still reviews and merges that PR.

## Handoff checklist for Nick

- Share the tested commit and collected evidence path.
- Identify whether Nick will call the RAG retrieval route or the Chroma SDK directly.
- Use an address reachable from his actual runtime: Docker service name, same-host published port, or authenticated cloud URL.
- Confirm his caller sends `{"query":"window repairs"}` to `/retrieve` when he wants context only.
- Run the boundary probe inside the actual caller; retain its observed ID/start time and result.
- Have the agreed owner run the complete `/analyze` request with the deployed model/resolver/Gemini configuration and save its output/log evidence.

## Primary references

- [Chroma client/server mode](https://docs.trychroma.com/docs/run-chroma/client-server)
- [Chroma Python clients](https://docs.trychroma.com/reference/python/client)
- [Docker Compose networking](https://docs.docker.com/compose/how-tos/networking/)
- [Cloud Run container contract](https://docs.cloud.google.com/run/docs/container-contract)
- [Cloud Run service-to-service authentication](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)
