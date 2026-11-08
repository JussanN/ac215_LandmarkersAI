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

Follow [the serving integration guide](../../docs/M3_RAG_SERVING.md) to restore
a manifest-selected snapshot and exercise the HTTP application. Serving requires
an existing nonempty index; retrieval errors return HTTP 503 and generation
errors return HTTP 502. Explicit indexing remains available through rag-index.
