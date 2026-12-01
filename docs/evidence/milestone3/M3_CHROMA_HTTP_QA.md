# Chroma HTTP serving: explanation and Q&A guide

## What this document covers

This guide explains Liam's separate Chroma HTTP increment, originally committed at [`93191e29f5226f5ee97a91a6a11b82332d93ec37`](https://github.com/JussanN/ac215_LandmarkersAI/commit/93191e29f5226f5ee97a91a6a11b82332d93ec37). It is a reading guide for that contribution and its annotation update, not a claim that every teammate's code has been reviewed or annotated.

The original runtime modules already contained detailed inline comments. This update fills gaps in the host workflow scripts, the server tests, other host tests, and the separate Compose configuration. Existing runtime modules, prompts, model selection, ports, artifact pins, query settings, and test behavior are preserved. Comments explain meaningful statements and configuration fields. Multiline prompt text, embedded script strings, blank lines, and closing punctuation are not modified merely to add a `#` to every physical line.

Use the comments to understand the purpose, input, output, and failure condition of each step. During a Q&A, explain those relationships in your own words and show the relevant function or evidence record.

## A short explanation of my contribution

> I built a reproducible handoff from our versioned RAG inputs to a saved Chroma index, published that snapshot to GCS, and verified that it can be restored. I then added a separate Chroma HTTP server so the RAG app can query it over a network instead of opening the database files itself. The app exposes a retrieval-only route for Nick's separate Gemini component and preserves the existing combined query route. I tested the real collection, a server restart, and the common-v3 RAG service. The next integration proof is a request from Nick's actual caller, followed by the complete application request. The existing local checks do not establish that those later steps have passed.

The earlier real-data checkpoint records **1,127 rule chunks**, **20,000 permit records**, and **21,127 total records**. Permit selection is capped at the first 20,000 records in the selected CSV order. This cap is a reproducible demonstration selection; it is not a claim of statistical representativeness. Read the [original evidence folder](https://github.com/JussanN/ac215_LandmarkersAI/tree/93191e29f5226f5ee97a91a6a11b82332d93ec37/docs/evidence/milestone3/chroma-http/server-20261109-004947-d7b2d8) for its exact source, image, artifact, and process identities.

## The three different things called “RAG” in conversation

| Thing | What it actually is | How it is used |
|---|---|---|
| GCS snapshot | A versioned archive and manifest describing a saved Chroma index | Download and verify it before serving; a bucket has no Chroma query port. |
| Chroma server | A process that owns a restored database directory and exposes the database HTTP API | A compatible Chroma client sends collection and vector-query requests to it. |
| RAG application | The app that validates inputs, retrieves rule and permit context, and optionally calls Gemini | Nick can call `/retrieve` for context or `/query` for the existing combined behavior. |

The stored document embeddings are reused. A new text question still needs a query embedding in the same vector space; that is different from embedding the entire corpus again.

## Read these files in order

| File | What to explain on screen |
|---|---|
| [Main handoff](M3_CHROMA_HTTP.md) | Artifact identity, endpoints, contracts, evidence, and limits. |
| [Separate Compose configuration](../docker-compose.chroma-http.yml) | Which process owns the database; internal versus host ports; mounts and readiness. |
| [Server startup](../services/rag_service/src/chroma_server.py) | `validate_prepared`, `prepare`, and `server_command`: artifact checks, reuse, and starting the actual server. |
| [HTTP client](../services/rag_service/src/vector_db.py) | `_http_selection`, `get_chroma_client`, and `get_chroma_collection`: strict HTTP selection, authentication, caching, and existing collections. |
| [RAG app](../services/rag_service/src/app.py) | `ready_collection`, `RagHandler.do_POST`, and `generate_report`: request validation, type-filtered retrieval, and optional generation. |
| [HTTP verification](../services/rag_service/src/chroma_http_check.py) | `verify_http`: live counts, vector dimension, actual retrieval, and evidence scope. |
| [Local workflow](../scripts/chroma_http_stack.py) | `source_hashes`, `Stack.build`, `prepare`, `check`, `restart_check`, and `collect`: reproducibility and honest checkpoints. |
| [Common-v3 integration](../scripts/chroma_http_v3.py) | The generated override, preserved `rag_service` contract, ownership checks, and caller boundary. |
| [Cloud helper](../scripts/chroma_http_cloud.py) | Image publication and private deployment are explicit later steps; reading this code does not prove it has run. |
| [Direct client example](../scripts/nick_chroma_client.py) | Same embedding model, existing collection, and separate rule/permit queries. |
| [Caller probe](../scripts/check_chroma_peer.py) | Why a request inside the actual caller environment proves more than a host-only request. |
| [Server tests](../services/rag_service/tests/test_chroma_http_server.py) and [serving tests](../services/rag_service/tests/test_chroma_http_serving.py) | What controlled fixtures verify, and why they are separate from the real-data check. |
| [Host tests](../tests/test_chroma_http_stack.py), [cloud tests](../tests/test_chroma_http_cloud.py), and [v3 tests](../tests/test_chroma_http_v3.py) | Guarding configuration, source identity, caller checks, and stale evidence. |
| [Annotation verifier](../scripts/verify_chroma_comments.py) | How reviewers can establish that annotations preserve executable Python and Compose settings. |

## Ports and interfaces Nick can use

| Where the caller runs | Raw Chroma | RAG context only |
|---|---|---|
| Liam's Docker host, default standalone stack | `http://127.0.0.1:18000` | `http://127.0.0.1:18003/retrieve` |
| Attached standalone Docker network | `http://chroma:8000` | `http://rag_http:8001/retrieve` |
| Common-v3 application network | Requires the appropriate Chroma network attachment for direct database access | `http://rag_service:8001/retrieve` |
| Liam's Docker host, common-v3 app | Same standalone database listener | `http://127.0.0.1:18002/retrieve` |
| Nick's separate laptop or deployed service | Requires a reachable deployment or running local copy | Requires a reachable RAG application; Liam's loopback address is not remote access. |

A Cloud Run deployment made by the Chroma cloud helper exposes the **raw database API**. It does not also deploy the app's `/retrieve` or `/query` routes. Nick's actual branch, runtime location, and chosen interface determine which remaining connection must be tested. Docker's [networking documentation](https://docs.docker.com/compose/how-tos/networking/) explains service-name resolution and host/container port differences.

## Likely Q&A questions and sample explanations

### 1. Why was a separate Chroma server needed?

The earlier workflow restored a persistent database that an application could open locally. It did not by itself make a database listener available to another process. The new server owns the restored database files. The app uses `HttpClient` to query that process. This makes the database connection explicit and gives Nick an actual network interface to integrate with.

Show `docker-compose.chroma-http.yml`, `chroma_server.py`, and `vector_db.py`. Distinguish the Chroma listener on container port 8000 from the RAG application on container port 8001.

### 2. What exactly was uploaded to GCS?

The RAG artifact is a compressed saved Chroma index, `chroma.tar.gz`, accompanied by `manifest.json`. The selected destination is under `gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/`. The manifest and receipts identify the dataset, index build, counts, embedding configuration, object generations, and archive checksum. GCS stores the artifact; the Chroma process serves queries after restoration.

Show the artifact table in `M3_CHROMA_HTTP.md` and the restore receipt. Do not describe the bucket itself as a running vector database.

### 3. What does the manifest prove, and what do the live checks prove?

The pinned object generations select particular GCS object versions. The archive SHA-256 checks the downloaded snapshot's bytes against the expected artifact. The live HTTP checks then verify the collection, counts, vector dimension, and known retrieval results. The app's health check compares its configured producer manifest with the live collection name and total count. That health response alone is not cryptographic proof of every byte in a remote database.

Show `validate_prepared`, `verify_http`, and `ready_collection`. Keeping these checks separate avoids treating one metadata file or an open port as complete verification.

### 4. Why use MiniLM and 384 dimensions when querying?

The saved document vectors were created with `all-MiniLM-L6-v2`, which produces 384-dimensional vectors in this workflow. Query vectors must use that same embedding model and dimension to make comparison meaningful. A different model can be incompatible even if it happens to have the same dimension. The client and checks preserve the producer's embedding configuration.

Show the manifest's embedding fields and the direct client example. A first uncached query may download the query model; it does not recreate all stored embeddings.

### 5. Why retrieve rules and permits separately?

The application filters on metadata type and retrieves two rule matches and two permit matches. This supplies both regulatory context and historical cases instead of letting one source type occupy all results. It returns source IDs, documents, metadata, and distances alongside text. A raw distance is a retrieval score, not a calibrated confidence probability.

Show the two `collection.query` calls and `result_matches` in `app.py`. This check confirms usable results, not legal correctness or retrieval relevance across all possible questions.

### 6. What is the difference between `/retrieve` and `/query`?

`/retrieve` returns context and matches, with `generation_performed: false`. Its early return prevents a Gemini call. `/query` follows retrieval with the existing prompt and a Gemini request, then returns a report. Nick can use `/retrieve` when his separate Gemini service will compose the final response, avoiding an unintended second generation step.

Show the early return in `RagHandler.do_POST` and then `generate_report`. The default HTTP/restart checks use `/retrieve`, so they do not establish Gemini success.

### 7. How are failures represented?

Malformed or invalid request fields produce HTTP 400. An unavailable index or failed retrieval produces HTTP 503. A failed or empty generation produces HTTP 502. Unknown routes produce HTTP 404. The application does not turn these failures into a successful fabricated report. Operator diagnostics remain in service logs.

Show the validation, retrieval, and generation exception boundaries in `app.py`. Explain why Gemini should not be called when retrieval has already failed.

### 8. What does restart verification establish?

The helper restarts this stack's Chroma service, confirms that its start time changed, and repeats actual retrieval checks. This demonstrates that the selected persisted server directory still serves the expected corpus after a process restart. It does not establish disaster recovery for every hosting environment or durable writes on an ephemeral cloud instance.

Show `Stack.restart_check` and `restart.json`. The original GCS snapshot remains the versioned artifact from which a fresh server can be restored.

### 9. Why keep source hashes, image IDs, and container identities?

A pass should identify the code and processes that were actually exercised. Raw source hashes bind the built image to its inputs. Docker image IDs identify the local image. Container IDs and start times catch replacement or restart after a check. Selection hashes include relevant configuration. Collection refuses stale evidence instead of attaching an earlier success to a changed setup.

Show `source_hashes`, `require_image`, `selection`, and `collect`. The source fingerprint includes service tests, so even comments in those tests change the hash. That is why this annotation update needs a fresh image/checkpoint before claiming its new fingerprint was exercised.

### 10. What has actually passed so far?

The supplied terminal output for the original increment reported 21 host tests and 58 service tests, real-data HTTP retrieval, restart verification, and common-v3 retrieval. These are evidence for the original tested image and source. Nick's actual caller remained pending. The complete `/analyze` request, a new private cloud endpoint, and end-to-end model/Gemini behavior were not established by those checks.

Show the original `handoff.json` and the corresponding JSON records. If a later evidence folder exists, use its actual statuses rather than this document as a live status dashboard.

### 11. Why can the gcloud CLI fail while a Docker GCS restore worked?

The CLI's selected user credentials and the ADC credentials used by client libraries are separate configurations by default. Displaying the selected CLI account does not refresh its token. The reported `TokenRefreshError` happened during the first resource lookup, so the later lookups did not run. Reauthenticate the intended CLI account interactively, then retry. The supplied error does not by itself prove an IAM or billing problem.

Google documents the [CLI login flags](https://docs.cloud.google.com/sdk/gcloud/reference/auth/login) and the [separation between ADC and CLI credentials](https://docs.cloud.google.com/docs/authentication/application-default-credentials). The CLI-only repair omits `--update-adc` because that flag overwrites the existing ADC file. Never show token values or the ADC JSON during the Q&A.

### 12. What remains for Nick's integration?

Identify his actual calling application and its runtime location, choose the database API or the RAG application route, and run a request from that environment. For local Docker, it needs the correct network and service address. For private Cloud Run, the deployed caller needs invocation permission and an ID token whose audience is the receiving service URL. A developer's successful test token does not establish that the deployed caller's identity works.

After the boundary request passes, the team should run one complete application request using the agreed resolver, model, RAG, and generation configuration and retain its evidence. See Google's [service-to-service authentication guide](https://docs.cloud.google.com/run/docs/authenticating/service-to-service).

## How the annotation update is validated

Run `python3 scripts/verify_chroma_comments.py` from the checkout. It reads the original source directly from commit `93191e2`, checks before/after SHA-256 values from `M3_CHROMA_COMMENTS_VALIDATION.json`, compares Python ASTs and executable token sequences, and checks that Compose edits only append comments. It does not execute imported application modules, contact cloud services, or infer runtime success.

The new guide and verifier are additional documentation/tooling. The four application runtime modules are byte-identical. Added test comments still change the image-source fingerprint, and Compose comments change the configuration-selection hash. The bundle's `RUN_COMMANDS.md` therefore gives a fresh build, unit, start, query, restart, common-v3, and collection sequence. Reuse the existing restored database and model cache. Keep the original evidence folder unchanged; collect a separate timestamped folder for the new selection.

## A practical screen-sharing order

1. Open the PR and the latest commit, explaining the scope of your contribution.
2. Show the pinned artifact table and the original or newest actual handoff evidence.
3. Show the Compose ports, `HttpClient`, and `/retrieve` early return.
4. Explain one meaningful failure test and one real-data/restart check.
5. State the exact remaining caller/full-request checks and the team's chosen next action.

Prepare to explain why a line exists, what changes when its setting changes, and what a failure means. Comments support that explanation; they are not a substitute for understanding the code.
