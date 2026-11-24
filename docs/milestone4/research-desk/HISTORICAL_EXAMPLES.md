# Reading the Milestone 3 examples

Use these tables alongside the original Milestone 3 RAG guides. Each number locates a command line or an API example in the linked file. Some examples publish data, run Gemini, or stop a service. For the current Milestone 4 demo, use the [team run guide](TEAM_RUN.md).

## [docs/M3_CHROMA_HTTP.md](../../M3_CHROMA_HTTP.md)

### Retrieval only

| Source line | What it does |
|---:|---|
| 69 | Open the JSON request body sent to the retrieval endpoint. |
| 70 | Supply the example query used to find matching rules and permits. |
| 71 | Close the request body after the query. |

## [docs/M3_RAG_CLOUD.md](../../M3_RAG_CLOUD.md)

### Milestone 3: one-command versioned RAG indexing

| Source line | What it does |
|---:|---|
| 7 | Run the one-off index builder from the rag-setup Compose profile and remove its container when it exits. |

### A. One-time setup in WSL

| Source line | What it does |
|---:|---|
| 55 | Open the existing RAG checkout. |
| 56 | Review any existing changes before applying another bundle. |
| 62 | Authenticate as the Google user granted access to the shared bucket. |
| 71 | Export the exact v3 metadata, check ADC presence, and create user-owned runtime directories. |
| 72 | Load saved runtime settings into this shell. |
| 73 | Confirm the Docker engine is available. |
| 74 | Validate Compose without starting containers or printing interpolated settings. |

### B. Build the real-data index locally first

| Source line | What it does |
|---:|---|
| 96 | Restore the settings after opening or restarting WSL. |
| 97 | Make this first run a local artifact verification without a GCS write. |
| 98 | Use Jussan's confirmed corpus cap. |
| 99 | Release any local database handles before selecting a new index. |
| 100 | Keep transient run logs outside Git and image contexts. |
| 101 | Preserve the indexer's exit status when its output is sent through tee. |
| 102 | Run the complete local workflow and keep its progress/error log. |

### C. Publish without rebuilding the index

| Source line | What it does |
|---:|---|
| 139 | Restore user identity, ADC path, and the output mount after a shell restart. |
| 140 | Use this only if it is the agreed artifact prefix. |
| 141 | Preserve an upload failure while retaining a terminal log. |
| 142 | Upload the current completed snapshot without rebuilding embeddings. |

### D. Verify the shared artifact once

| Source line | What it does |
|---:|---|
| 173 | Download the exact published generation and verify a fresh restored index. |

### E. Future normal runs remain one command

| Source line | What it does |
|---:|---|
| 188 | Load the configured output prefix and upload mode. |
| 189 | Retrieve, build, verify the local snapshot, and publish it in one normal command. |

### F. Remove the two legacy tracked RAG inputs after retrieval works

| Source line | What it does |
|---:|---|
| 201 | Stop tracking the inherited raw RAG assets after replacement retrieval is verified. |

### H. Serving handoff

| Source line | What it does |
|---:|---|
| 233 | Build the updated serving image and open the selected completed index. |

### Focused verification commands

| Source line | What it does |
|---:|---|
| 274 | Check exact tag export, idempotence, and preservation of conflicting metadata. |
| 275 | Check artifact integrity and mocked cloud boundaries without credentials. |

## [docs/M3_RAG_LOCAL.md](../../M3_RAG_LOCAL.md)

### Run from the RAG service directory

| Source line | What it does |
|---:|---|
| 30 | Install the dependency versions already recorded in this service's lockfile. |
| 31 | Validate the two named files without loading the embedding model. |
| 32 | Build a new bounded local index and its manifest. |
| 33 | Open the existing index, check counts, and retrieve one result of each source type. |

## [docs/M3_RAG_NICK_HANDOFF.md](../../M3_RAG_NICK_HANDOFF.md)

### API contract

| Source line | What it does |
|---:|---|
| 38 | Open the example query body for the RAG service. |
| 39 | Pass the proposed window work as the retrieval query. |
| 40 | Supply an empty property-context object in this minimal request. |
| 41 | Supply an empty upstream classifier result in this example. |
| 42 | Close the RAG request object. |
| 63 | Open the example health response for a restored index. |
| 64 | Report that the health check passed. |
| 65 | Identify the RAG service that returned this response. |
| 66 | Name the open Chroma collection. |
| 67 | Report the number of records observed in this example. |
| 68 | Identify the dataset release associated with the collection. |
| 69 | Identify the particular index build checked by this run. |
| 70 | Close the health response. |

### First startup on a checkout with these tools

| Source line | What it does |
|---:|---|
| 95 | Initialize local handoff state so this checkout can track its own runs. |
| 96 | Build the existing locked RAG image. |

### Producer: migrate the completed snapshot

| Source line | What it does |
|---:|---|
| 109 | Copy the verified publication inputs, upload to landmarkersai, and verify the remote snapshot. |

### Consumer: restore and serve independently

| Source line | What it does |
|---:|---|
| 127 | Download a fresh consumer and verify counts plus the saved query IDs. |
| 128 | Leave the local HTTP service running after this command returns. |
| 129 | Make one real RAG/Gemini request and retain evidence. |
| 136 | Restore precisely the version Liam verified. |
| 137 | Start Nick's own local RAG API. |
| 138 | Check readiness without generating another answer. |

### Connect the existing v3 orchestrator

| Source line | What it does |
|---:|---|
| 154 | Stop this helper's standalone reader, then start only the selected v3 rag_service. |
| 155 | Verify the actual Compose service with one real query. |
| 168 | Read the caller container's configured RAG host/port and verify the expected index. |
| 169 | Optionally send one real RAG-only request from that caller container. |

### Evidence and remaining integration

| Source line | What it does |
|---:|---|
| 185 | Collect only consistent new-bucket restore, database and successful HTTP records. |

### Stop the service deliberately

| Source line | What it does |
|---:|---|
| 220 | Remove only this checkout's owned standalone service container. |
| 226 | Stop the Compose RAG service and keep its restored index and evidence files. |

## [docs/M3_RAG_SERVING.md](../../M3_RAG_SERVING.md)

### 1. Run focused tests and build the local image

| Source line | What it does |
|---:|---|
| 41 | Verify the serving changes before using cloud inputs. |
| 42 | Preserve a failed test or build exit status. |
| 43 | Open the RAG checkout. |
| 44 | Run the isolated restore and HTTP behavior tests. |
| 45 | Restore the existing Compose mounts and user IDs. |
| 46 | Use the Harvard account's existing ADC file. |
| 47 | Supply the project referenced during Compose parsing. |
| 48 | Build the changed code with the existing locked environment. |
| 49 | Keep the tested image available for the next command. |

### 2. Restore an independent consumer copy

| Source line | What it does |
|---:|---|
| 57 | Restore the published artifact into a new consumer directory. |
| 58 | Stop if restoration or database verification fails. |
| 59 | Use the existing RAG checkout. |
| 60 | Restore runtime mounts and project settings. |
| 61 | Use your existing user ADC. |
| 62 | Supply the Compose project variable. |
| 63 | Create a new consumer directory without reusing any existing index. |
| 64 | Keep operational results outside Git. |
| 65 | Save this consumer ID for subsequent blocks. |
| 66 | Download and retain the existing artifact using only its publication identity. |
| 67 | Reopen and query the independent consumer copy. |
| 68 | Show the actual counts and query IDs. |
| 69 | Print success only after both commands finish. |
| 70 | Retain the separate consumer copy and its receipt. |

### 3. Exercise the actual RAG HTTP service

| Source line | What it does |
|---:|---|
| 84 | Start an isolated local RAG service and run one real request. |
| 85 | Stop on startup, identity, retrieval, or generation failure. |
| 86 | Open the RAG checkout. |
| 87 | Restore existing ADC/cache mounts and user IDs. |
| 88 | Select the consumer copy created in the previous block. |
| 89 | Use the same user ADC as the successful restoration. |
| 90 | Select the shared project explicitly. |
| 91 | Name only this temporary local test container. |
| 92 | Locate the new consumer's artifact identity. |
| 93 | Require successful independent restoration. |
| 94 | Configure the temporary HTTP process without editing the team's Compose architecture. |
| 95 | Start only this one service container. |
| 96 | Run it in the background while the check sends HTTP requests. |
| 97 | Keep its logs and cleanup tied to this run. |
| 98 | Publish the test endpoint only on the laptop's loopback interface. |
| 99 | Open the independent GCS-restored database. |
| 100 | Require the selected existing collection. |
| 101 | Use the shared project for the Gemini request. |
| 102 | Preserve the existing generation location unless explicitly configured otherwise. |
| 103 | Preserve the team's current default generation model. |
| 104 | Finish the temporary service options. |
| 105 | Preserve an existing container with this name instead of taking ownership of it. |
| 106 | Explain the naming collision. |
| 107 | Leave the existing container intact. |
| 108 | Finish checking the temporary container name. |
| 109 | Preserve diagnostics and remove only the temporary container started above. |
| 110 | Retain startup and request diagnostics locally. |
| 111 | Release the local port after success or failure. |
| 112 | Finish the cleanup function. |
| 113 | Capture logs and clean up even if Docker fails while starting the container. |
| 114 | Override the indexing command with the actual HTTP application. |
| 115 | Check readiness and make one real RAG request, with no generation retry. |
| 116 | Keep JSON evidence and diagnostics after the local test container is removed. |

## [services/rag_service/README.md](../../../services/rag_service/README.md)

### 1. Build the selected RAG release

| Source line | What it does |
|---:|---|
| 49 | Download selected DVC inputs, reuse the chunker, and verify/publish a snapshot. |

### 5. Run the evaluations

| Source line | What it does |
|---:|---|
| 89 | Select the locked RAG service environment for the evaluation on the next line. |
| 90 | Run the output evaluator against the service benchmark. |
| 96 | Use the same locked service environment for the comparison command. |
| 97 | Compare baseline and RAG responses using the query evaluator. |

### Verified Milestone 3 Cloud Run test

| Source line | What it does |
|---:|---|
| 143 | Build and exercise a committed-source image with the local stage of the Milestone 3 test helper. |
| 151 | Read the evidence-directory path from the operator so the next command can reuse its records. |
| 152 | Check the existing deployment and its authenticated endpoints against that run’s evidence. |

## Documents without runnable examples

These documents describe the implementation and its verification in prose and tables.

- [docs/M3_CHROMA_HTTP_QA.md](../../M3_CHROMA_HTTP_QA.md)
- [docs/M3_RAG_LINE_BY_LINE.md](../../M3_RAG_LINE_BY_LINE.md)

The [project overview](../../../README.md) includes a text diagram of the service flow. The directory tree in the RAG service README and the artifact paths in the cloud guide are also reference diagrams.
