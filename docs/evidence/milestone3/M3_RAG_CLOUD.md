# Milestone 3: one-command versioned RAG indexing

This increment finishes the input-download, existing-chunker, snapshot, and GCS
publication workflow requested by Jussan. It preserves:

```bash
docker compose --profile rag-setup run --rm --build rag-index # Normal indexing command after one-time setup.
```

It does not depend on the model splits, W&B, Vertex training, or Step 3 pipeline.
Jussan's `milestone3-stage3` work can proceed independently. The current RAG
feature already includes the Stage 2 snapshot merged at `4a6d68c`.

## Confirmed choices

| Setting | Value |
| --- | --- |
| Shared project | `apcomp-215-508000` |
| Existing data bucket | `ac215-landmarkersai-data` |
| DVC remote | `gs://ac215-landmarkersai-data/dvc-store` |
| Data tag | `data-2026-10-26_v3` |
| Source commit | `3fb7f0fbf5f0b38fd2ac51134cf0e11fc6994862` |
| Prepared permits MD5 | `dd613d91b845aa4ff0f4d8b7f0f1a8d9` |
| Rules PDF MD5 | `4d59c4d4e7abad7db7d182219687c3a3` |
| Operational permit cap | 20,000, explicitly passed to the local builder |
| Permit selection | First records in the selected CSV's existing order |
| Permit batch size | 5,000, preserved from the existing chunker |
| Embedding | Chroma default `all-MiniLM-L6-v2`, local CPU inference |
| Database library | Chroma 1.5.9, pinned for snapshot compatibility |

The full source CSV has 88,428 rows. The agreed index uses up to 20,000 of them
and the complete selected rules PDF. Selecting the newest applications would be
a separate corpus change. This increment makes no retrieval-quality claim.

## What can proceed now

Local setup, downloading the existing released inputs, building the index,
snapshot verification, and code review can proceed without Meghan's unfinished
model work. Before the shared upload, coordinate the output prefix and ensure
the executing account has object-create and object-read permission there.

`gs://ac215-landmarkersai-data/rag-indexes` is a proposed output prefix, not a
confirmed team decision. The code leaves `RAG_OUTPUT_URI` empty initially.
Meghan's input-read access is already useful; it does not prove artifact-write
access. This workflow creates no bucket, VM, Vertex job, Cloud Run service, or
managed vector database. GCS reads/uploads still use normal storage/request
billing; indexing runs on the local Docker host.

## A. One-time setup in WSL

Use the existing feature checkout. The downloaded bundle installer applies a
patch and creates a local backup reference; it does not commit or push.

```bash
cd "$HOME/projects/LandmarkersAI-m3-rag-local" # Open the existing RAG checkout.
git status --short --branch # Review any existing changes before applying another bundle.
```

If user ADC is missing or belongs to the wrong account, run this separately:

```bash
gcloud auth application-default login # Authenticate as the Google user granted access to the shared bucket.
```

The Python clients use ADC. `gcloud auth login` alone configures the CLI and is
not a substitute for ADC. Do not display, commit, or share the credentials JSON.

After applying this increment:

```bash
bash scripts/configure_rag.sh # Export the exact v3 metadata, check ADC presence, and create user-owned runtime directories.
source var/rag-session.env # Load saved runtime settings into this shell.
docker info --format 'Docker server: {{.ServerVersion}}' # Confirm the Docker engine is available.
docker compose --profile rag-setup config --quiet # Validate Compose without starting containers or printing interpolated settings.
```

The preparation script reads the two pointers and `.dvc/config` with `git show`
from the exact selected commit. It never checks out another branch or changes
Meghan's tracked data. It writes four small metadata files under
`var/rag-sources/`. Identical preparation is safe to repeat; differing existing
metadata is preserved and reported as an error.

`var/rag-session.env` is ignored local configuration. It records the host UID,
GID, metadata/cache paths, shared project, cap, and upload mode. It contains a
credential-file path, not credential contents. Existing session settings are
preserved when setup is repeated. An absent root `.env` is created empty only
because the existing serving service references it; configure serving credentials
separately when running the app.

## B. Build the real-data index locally first

Stop the local RAG reader before selecting another index. This affects only the
local Compose service; it does not stop a cloud deployment.

```bash
source var/rag-session.env # Restore the settings after opening or restarting WSL.
export RAG_UPLOAD=0 # Make this first run a local artifact verification without a GCS write.
export RAG_MAX_PERMITS=20000 # Use Jussan's confirmed corpus cap.
docker compose stop rag_service # Release any local database handles before selecting a new index.
mkdir -p var/rag-logs # Keep transient run logs outside Git and image contexts.
set -o pipefail # Preserve the indexer's exit status when its output is sent through tee.
docker compose --profile rag-setup run --rm --build rag-index 2>&1 | tee var/rag-logs/build.log # Run the complete local workflow and keep its progress/error log.
```

The first successful default embedding invocation downloads the MiniLM model.
Subsequent jobs reuse the mounted cache. The CPU build may take time; progress
comes from the existing chunker. Do not start a second full run because output
is temporarily quiet during embedding.

Success ends with `LOCAL_READY`, the run ID, data version, actual counts, and
snapshot SHA-256. This means local build/restore verification passed. It does
not mean the artifact was uploaded. `gcs_uploaded` is explicitly false in this
record. The actual rule-chunk count is measured from this PDF and chunker, not
borrowed from a previous Milestone 2 implementation.

Each run stores these paths under `services/rag_service/chroma_db/runs/<run-id>/`:

| Path | Meaning |
| --- | --- |
| `index/manifest.json` | Input provenance, index settings/counts, implementation and lockfile hashes |
| `index/chroma/` | Complete local database files |
| `chroma.tar.gz` | Quiescent snapshot containing only `index/` |
| `snapshot.json` | Archive hashes, producer-manifest hash, and local restore/query evidence |
| `publication.json` | Exact external manifest, written when publication is attempted |
| `upload-receipt.json` | Successful shared artifact URIs and object generations |
| `remote-verification.json` | Successful GCS download/restore/query evidence |

The `current` relative symlink selects the latest locally verified `index/`.
Previous run directories remain available. A failed build never changes that
selection. The serving path is `chroma_db/current/chroma`, and the app is
configured to reject a missing index rather than create an empty database.

## C. Publish without rebuilding the index

After the output prefix is agreed, set the real destination. The example below
uses the proposed prefix; change it if Meghan selects another one.

```bash
source var/rag-session.env # Restore user identity, ADC path, and the output mount after a shell restart.
export RAG_OUTPUT_URI='gs://ac215-landmarkersai-data/rag-indexes' # Use this only if it is the agreed artifact prefix.
set -o pipefail # Preserve an upload failure while retaining a terminal log.
docker compose --profile rag-setup run --rm rag-index uv run --no-sync python -m src.rag_index publish 2>&1 | tee var/rag-logs/publish.log # Upload the current completed snapshot without rebuilding embeddings.
```

The explicit `publish` command requests a cloud write even if the saved default
mode is `RAG_UPLOAD=0`. To retry a specific earlier run, append
`--run-id <the-run-id-printed-by-that-build>` to the Python command.

The objects are:

```text
<RAG_OUTPUT_URI>/<data-version>/<run-id>/chroma.tar.gz
<RAG_OUTPUT_URI>/<data-version>/<run-id>/manifest.json
```

The archive is uploaded first. The manifest is uploaded last and records the
archive's exact generation, size, MD5, SHA-256, and index provenance. Both uploads
use `if_generation_match=0`; an existing object is never overwritten. An
identical partial upload can be retried; a different object at that path causes
an error. A protocol using unique names and create-only writes is not a bucket
retention policy: another privileged user could still delete objects.

Success prints `PUBLISHED` and exact handoff URIs. If a 403 occurs, the completed
local run remains available. Share the permission error and destination with
Meghan, then rerun `publish` after access is corrected. Do not rebuild embeddings
to fix an IAM error.

## D. Verify the shared artifact once

After the first successful publication:

```bash
docker compose --profile rag-setup run --rm rag-index uv run --no-sync python -m src.rag_index verify-upload 2>&1 | tee var/rag-logs/verify-upload.log # Download the exact published generation and verify a fresh restored index.
```

This makes a real GCS download, validates the snapshot SHA-256, extracts it into
a temporary directory, and checks the original counts and query IDs. Success
prints `REMOTE_VERIFIED`. It leaves the serving index intact and removes the
temporary download/restoration. This is operational handoff evidence, not a
retrieval-quality evaluation or Cloud Run deployment test.

## E. Future normal runs remain one command

For later builds that should also publish, configure the saved session file's
`RAG_OUTPUT_URI` and `RAG_UPLOAD=1`, then load it. After configuration:

```bash
source var/rag-session.env # Load the configured output prefix and upload mode.
docker compose --profile rag-setup run --rm --build rag-index # Retrieve, build, verify the local snapshot, and publish it in one normal command.
```

Stop a running local RAG reader before a new indexing run. New builds get unique
IDs automatically. Keep upload-only retry for an already completed run.

## F. Remove the two legacy tracked RAG inputs after retrieval works

Only after the real workflow reaches `LOCAL_READY`, remove these exact files
from current Git tracking while retaining their local copies:

```bash
git rm --cached -- services/rag_service/input-datasets/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf services/rag_service/input-datasets/lpc_permits.zip # Stop tracking the inherited raw RAG assets after replacement retrieval is verified.
```

The patch already adds Git/Docker exclusions. Ignore rules alone do not untrack
existing files. This cleanup leaves historical commits intact and does not
remove model trainer archives, evidence images, or unrelated documents.

The snapshot stores Chroma's indexed documents and vectors, as required for
restoration, but does not include raw input PDF/CSV files as separate members.

## G. Evidence and review

Copy only the small JSON records for the successful run into a new evidence
folder. Keep full databases, snapshots, model caches, credentials, and transient
logs out of Git. The bundle's evidence-copy helper provides the exact command.
Existing October 31 synthetic evidence remains historical.

Review against `milestone3-stage2` with the current RAG feature as the compare
branch. A follow-up commit is appropriate; do not rewrite the earlier merge or
merge the old broad pipeline prototype into this RAG increment.

Before committing, inspect `git diff --stat`, `git diff --check`, and the staged
file list. Stage the implementation files, the two legacy input removals, and
the small evidence records explicitly. The root runbook and service README now
refer to this workflow. Coordinate the eventual merge with the team's branch
owner; the installer does not merge into a shared branch.

## H. Serving handoff

When the separate LLM credentials and application settings are ready:

```bash
docker compose up -d --no-deps --build --force-recreate rag_service # Build the updated serving image and open the selected completed index.
```

`--build` matters because the one-shot job and service may have different Compose
image tags. `rag-index` building successfully does not update an already running
serving image. Normal application/API/Gemini checks remain part of the team's
serving and deployment work.

## Line-by-line review map

Handwritten Python, shell, and added Compose configuration include explanations
beside their meaningful lines. Enable word wrap in VS Code if long comments
extend beyond the screen. These comments explain purpose without changing data
or prompt strings. Generated formats are explained here rather than manually
annotated with invalid syntax.

| File/function | What to explain to Jussan |
| --- | --- |
| `scripts/prepare_rag_sources.py` | Resolve one exact data tag and export its public DVC metadata; no cloud operation or branch change |
| `scripts/configure_rag.sh` | Prepare user-owned mounts and save local non-secret settings; no data download or cloud write |
| `src/rag_index.py` CLI additions | Keep local subcommands and expose `run`, `publish`, and `verify-upload` |
| `rag_cloud.download_inputs` | Initialize a temporary no-SCM DVC project, preserve no-SCM locally, pull only two targets, and verify bytes |
| `rag_cloud.run_workflow` | Pass the explicit cap and provenance to the existing builder in a child process |
| `rag_cloud.make_snapshot` | Wait for clients to exit, archive only the index, and compare a fresh restoration |
| `rag_cloud.upload_file` / `publish` | Create-only uploads, safe identical retries, archive first, manifest last, and exact generation receipts |
| `rag_cloud.verify_publication` | Read the actual shared artifact and verify its restoration once |
| `src/vector_db.py` guard | Prevent serving from silently creating a missing current index |
| Compose and Dockerfile | Wire the unchanged command, mount ADC/read-only source metadata, preserve the model cache, and align serving paths |
| `pyproject.toml` | Pin Chroma and use the team's DVC/GCS versions in the RAG environment |
| `uv.lock` | Tool-generated transitive dependency resolution; its larger diff is not handwritten workflow logic |
| `source.json` | Generated exact tag/commit and pointer identities; JSON has no comment syntax |
| Index/snapshot/publication JSON | Generated evidence, with schema/field meanings described above |

The index manifest records the actual implementation file hashes and lockfile
hash. It does not falsely label an uncommitted working tree as a clean code
commit. Record the final Git commit alongside the evidence when reporting the
completed increment.

## Focused verification commands

```bash
python3 -m unittest discover -s services/rag_service/tests -p 'test_rag_source_export.py' -v # Check exact tag export, idempotence, and preservation of conflicting metadata.
PYTHONPATH=services/rag_service python3 -m unittest discover -s services/rag_service/tests -p 'test_rag_cloud.py' -v # Check artifact integrity and mocked cloud boundaries without credentials.
```

The supplied bundle reports its own measured checks separately. Docker execution,
the real 20,000-permit build, and live GCS permissions/publication must be verified
on the user's machine. Synthetic fixture success does not claim those results.

## Sources

- [DVC init: no-SCM deployment workspaces](https://doc.dvc.org/command-reference/init)
- [DVC pull: retrieve the data selected by pointer metadata](https://doc.dvc.org/command-reference/pull)
- [DVC Google Cloud Storage authentication](https://doc.dvc.org/user-guide/data-management/remote-storage/google-cloud-storage)
- [Google Cloud Storage request preconditions](https://docs.cloud.google.com/storage/docs/request-preconditions)
- [Chroma default embedding functions](https://docs.trychroma.com/docs/embeddings/embedding-functions)
