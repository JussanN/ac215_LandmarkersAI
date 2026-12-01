# Local RAG indexing increment

This document records the October 31 local subcommands. The current one-command
DVC/GCS workflow is in [M3_RAG_CLOUD.md](M3_RAG_CLOUD.md). Earlier fixture evidence
remains historical and is not evidence of a real-data cloud publication.

This increment adds a small independently runnable index builder using the
existing chunker. It accepts explicit staged inputs, writes a fresh local Chroma
index and manifest, and verifies an existing/restored index. It does not retrieve
data, publish to GCS, or change the serving application.

## Inputs

Stage exactly these filenames in one local directory:

- `lpc_permits.csv`
- `Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf`

The CSV must contain the fields consumed by the existing chunker: `docket`,
`address`, `worktypes`/`WorkTypes`, `lmnametype`/`LMNameType`, `borough`/`Borough`,
and `regulation_type`. A rules PDF with extractable text is required.

## Run from the RAG service directory

The following assumes `RAG_INPUT_DIR` and `RAG_OUTPUT_DIR` contain absolute paths.
Choose an output directory that does not exist. Input validation runs without
loading Chroma's embedding model.

```bash
uv sync --python 3.12 --locked  # Install the dependency versions already recorded in this service's lockfile.
uv run --no-sync python -m src.rag_index validate-inputs --input-dir "$RAG_INPUT_DIR"  # Validate the two named files without loading the embedding model.
uv run --no-sync python -m src.rag_index build --input-dir "$RAG_INPUT_DIR" --output-dir "$RAG_OUTPUT_DIR" --data-version local-review-v1 --source-kind local --max-permits 50  # Build a new bounded local index and its manifest.
uv run --no-sync python -m src.rag_index verify --index-dir "$RAG_OUTPUT_DIR" --query "window repairs"  # Open the existing index, check counts, and retrieve one result of each source type.
```

`--max-permits` defaults to 50 for this local increment. The original direct
chunker caller keeps its 20,000-row default. A different positive cap can be
supplied explicitly. The existing Chroma default embedding function is preserved:
all-MiniLM-L6-v2 with 384 dimensions in the locked Chroma 1.5.9 environment. It
runs locally; the first use downloads the model. The serving team's final
embedding choice remains a separate decision.

## Version identity

The manifest records input MD5/SHA-256, source label/revision, actual counts,
chunking/embedding settings, Chroma version, and hashes of this increment's three
Python files. It marks release approval as `not_asserted`. A source label alone
does not prove an approved team release.

To identify DVC input provenance, use `--source-kind dvc`, pass a full
`--source-revision`, and pass both `--expected-permits-md5` and
`--expected-rules-md5` from that revision's pointers. The command verifies the
bytes against the supplied hashes. The caller is responsible for selecting the
correct Git revision and retrieving the files; the builder does not infer Git
history or contact GCS.

## Restore check

Once the build/verify processes have exited, archive the complete output directory
(manifest plus `chroma/`). Restore it to a fresh directory and run `verify` there.
Use the same locked dependencies. Do not archive a directory while a server is
writing to it. This is a local artifact snapshot, not a live-server backup design.

The tiny synthetic smoke test delivered with the implementation bundle should
produce one rule chunk and two permit records, then return the same source IDs
after restoration. It verifies persistence and retrieval plumbing, not LPC answer
quality. Run the team's existing evaluation separately against the approved data.

## Scope of the change

- `src/rag_index.py`: validate, build, and verify commands.
- `src/config.py`: honors `CHROMA_PERSIST_DIR`.
- `src/chunker.py`: accepts explicit CSV name and row limit; handles a UTF-8 BOM.

Build and verify reject `CHROMA_SERVER_HOST` so this command cannot write to a
shared Chroma server. Existing application startup behavior, W&B/model training,
Vertex components, GCS publishing, and deployment are unchanged in this increment.

## Explanation of every command argument

| Argument | Meaning |
|---|---|
| `uv sync` | Synchronizes the service's Python environment. |
| `--python 3.12` | Selects Python 3.12 for this documented environment. |
| `--locked` | Requires the existing dependency lock to remain valid rather than updating it. |
| `uv run --no-sync` | Runs in the prepared environment without another dependency synchronization. |
| `python -m src.rag_index` | Executes the module as the CLI entry point. |
| `validate-inputs` | Checks file presence, file structure, and any supplied expected hashes. |
| `build` | Creates a fresh local Chroma index and manifest. |
| `verify` | Opens and checks an existing or restored index. |
| `--input-dir` | Receives an absolute directory containing the required CSV/PDF basenames. |
| `--output-dir` | Receives a new absolute directory for the generated index; an existing directory is rejected. |
| `--data-version` | Records a descriptive source label, without asserting team approval. |
| `--source-kind local` | Describes staged local files; `fixture` and `dvc` are the other supported classifications. |
| `--max-permits 50` | Limits this example to at most 50 source CSV records. |
| `--index-dir` | Identifies the directory containing `manifest.json` and `chroma/`. |
| `--query` | Requests a small retrieval check from each source type. |

`RAG_INPUT_DIR` and `RAG_OUTPUT_DIR` are caller-chosen paths, not cloud URLs.
The single-line commands keep the explanations outside shell continuations.

## Reading and evidence

See [the line-by-line guide](M3_RAG_LINE_BY_LINE.md) for the function map and the
unchanged multiline prompts/docstrings. Every nonblank code line outside those
strings has an inline explanation.

See [the evidence guide](evidence/milestone3/local-rag-20261031/README.md) for the
completed Docker smoke test and the separate real-source validation. Its JSON
files are preserved as generated and explained field by field in that README.
