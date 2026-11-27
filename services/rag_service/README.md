# LandmarkersAI RAG Service

The RAG service retrieves relevant NYC Landmarks Preservation Commission (LPC) information from ChromaDB and uses Gemini to generate a grounded response.

Run the commands in this guide from the repository root.

## Folder structure

```text
services/rag_service/
├── src/       # Application code
├── eval/      # Evaluation code
├── tests/     # Testing utilities
├── input-datasets/
└── chroma_db/ # Local ChromaDB storage
```

## Source files

### `src/` — application code

- **`config.py`**: Defines global paths, environment variables, model settings, and RAG configuration.
- **`app.py`**: Provides the RAG service API used by the end-to-end orchestrator.
- **`chunker.py`**: Reads the LPC rules PDF and permit CSV, splits the text recursively into chunks, and stores the chunks in ChromaDB.
- **`agent.py`**: Main RAG agent. It uses retrieved context to generate the final response.
- **`vector_db.py`**: Provides helper functions for connecting to ChromaDB and retrieving documents.

When no custom embedding function is specified, ChromaDB uses the local Sentence Transformers model `all-MiniLM-L6-v2`.

### `eval/` — evaluation only

- **`eval_outputs.py`**: Evaluates Gemini responses against `benchmark.json` using an LLM judge. It writes the results to `eval_outputs.json`.
- **`eval_query_rag.py`**: Compares three outputs:
  1. A baseline using only the user prompt.
  2. A baseline using the user prompt and additional instructions.
  3. The LandmarkersAI response using system instructions and retrieved RAG context.

### `tests/` — testing only

- **`test_loader.py`**: Checks whether the PDF and CSV files can be loaded.
- **`verify_db.py`**: Checks whether the ChromaDB collection contains the expected PDF and permit data and supports similarity search.

## 1. Build the selected RAG release

The operational workflow is documented in [the RAG cloud runbook](../../docs/M3_RAG_CLOUD.md).
It preserves the existing repository-root command:

```bash
docker compose --profile rag-setup run --rm --build rag-index # Download selected DVC inputs, reuse the chunker, and verify/publish a snapshot.
```

Run `bash scripts/configure_rag.sh` once after user ADC is configured, then
`source var/rag-session.env` in each new shell. Initial configuration performs
local verification; configure the output prefix and upload mode for publication.
The source PDF/CSV are retrieved into temporary storage instead of committed
under `input-datasets/`.

The operational corpus is the complete selected PDF and up to 20,000 permits,
in the CSV's existing order. The existing chunker keeps its batching and default
`all-MiniLM-L6-v2` embedding. No Gemini generation call is made during indexing.

Completed outputs live under `chroma_db/runs/<build-id>/`. The `current` symlink
selects a verified `index/`; the serving path is `chroma_db/current/chroma`.
Stop the local RAG service before indexing and rebuild/recreate it afterward.
Keep the same locked dependencies when restoring a snapshot.

## 2. Inspect local and shared artifacts

The local `validate-inputs`, `build`, and `verify` commands remain documented in
[the earlier local-increment guide](../../docs/M3_RAG_LOCAL.md). The new `run`
command connects them to versioned retrieval and publication. `publish` retries
only cloud writes; `verify-upload` downloads and restores the published archive.

The source tag/commit, input hashes, selected permit count, embedding settings,
code/lockfile hashes, snapshot SHA-256, and exact GCS object generations are
recorded in the manifests. Local and shared verification are reported separately.

## 3. Serving credentials

Indexing uses a read-only mount of the user's Application Default Credentials.
The existing application/Gemini credential setup remains in the root README;
configure that separately before starting the serving container or evaluations.

## 5. Run the evaluations

Evaluate generated responses against the benchmark:

```bash
uv run --directory services/rag_service --locked \
  python -m eval.eval_outputs
```

Compare the baseline and RAG-based responses:

```bash
uv run --directory services/rag_service --locked \
  python -m eval.eval_query_rag
```

The evaluation scripts require valid GCP credentials and access to the configured Gemini model.

## Serving the published snapshot

From the repository root, local Compose restores the published Chroma snapshot
and its matching index manifest before starting the RAG API. The service runs
on the Docker network. It needs read access to the published GCS objects at
startup. A full report also needs access to the configured Gemini model.

Set `GCP_PROJECT=apcomp-215-508000` in the root `.env`. By default Compose
mounts the existing `../secrets/llm-service-account.json` read-only. To use
your own authorized WSL application default credentials, set the host path:

```bash
export RAG_ADC_FILE="${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}/application_default_credentials.json"
docker compose up --build -d
docker compose exec -T orchestrator python -c 'from urllib.request import urlopen; print(urlopen("http://rag_service:8001/health", timeout=15).read().decode())'
```

Expect build `rag-20261101-174719-62c46847`, embedded mode, and 21,127 records.
The snapshot is restored again each time the RAG container starts. Existing
host Chroma databases are left in place.

Follow [the serving integration guide](../../docs/M3_RAG_SERVING.md) to restore
a manifest-selected snapshot and exercise the HTTP application. Serving requires
an existing nonempty index; retrieval errors return HTTP 503 and generation
errors return HTTP 502. Explicit indexing remains available through rag-index.

### Verified Milestone 3 Cloud Run test

The test service uses embedded Chroma. Cloud Run starts
`/bin/sh /app/rag_service/start-cloud-run.sh`, which restores the pinned GCS
snapshot before starting the HTTP service.

| Setting | Verified test value |
|---|---|
| Project and region | `apcomp-215-508000`, `us-central1` |
| Service and revision | `rag-service-test-liam`, `rag-service-test-liam-00002-gs2` |
| Image source commit | `dfb43d0` |
| Image repository | `us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/rag-service-test-liam` |
| Pushed image index digest | `sha256:e66726f2756488be4945a42170faf62d6168b2006f9099882b6721e539592915` |
| Verified Linux/AMD64 image manifest | `sha256:3c053272ac4b27229b9e31d06cf12b1964835888e12880ee04785aff027139ce` |
| `RAG_MANIFEST_URI` | `gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json` |
| `RAG_MANIFEST_GENERATION` | `1794127841762576` |
| Container settings | Port `8001`, memory `2Gi`, `GCP_LOCATION=global` |
| Chroma mode settings | Empty `CHROMA_SERVER_HOST`, `CHROMA_REQUIRE_HTTP=0` |

The authenticated cloud checks passed for the following endpoints.

- `GET /health` reported collection `nyc_landmarks` in embedded mode with
  **21,127 records** and build `rag-20261101-174719-62c46847`.
- `POST /retrieve` returned rule excerpts and permit precedents with populated
  docket and address fields, with `generation_performed: false`.
- `POST /query` with empty or failed prediction data returned the retrieved
  evidence and the message `Prediction unavailable. See the retrieved LPC rules and permit precedents.`

Use the [Cloud Run test helper](../../scripts/m3-rag-test-liam-check.sh) from the
repository root. The `local` stage builds and tests an image from committed source.
The `deploy` stage publishes the tested image by digest and deploys it to
`rag-service-test-liam` using the local evidence directory.

```bash
bash scripts/m3-rag-test-liam-check.sh local
```

To recheck the existing test deployment, enter the evidence directory from a
passing local run when prompted. The helper checks the ready revision, verifies
its image digest, and saves the authenticated HTTP responses.

```bash
read -r -p 'Evidence directory from the passing local run: ' RAG_EVIDENCE_DIRECTORY
bash scripts/m3-rag-test-liam-check.sh verify "$RAG_EVIDENCE_DIRECTORY"
```

The [17 King Street integration evidence](../../docs/evidence/milestone3/orchestrator-17-king.md)
records the orchestrator request, Vertex result, retrieved evidence, and report.

### Local Compose verification

On the `ms4-back-to-local` branch with the snapshot restore fix applied,
the orchestrator container reached `http://rag_service:8001/health`.
The RAG service reported build `rag-20261101-174719-62c46847` with 21,127 records.
A `POST /retrieve` request returned both rule and permit matches with
`generation_performed` set to `false`.
