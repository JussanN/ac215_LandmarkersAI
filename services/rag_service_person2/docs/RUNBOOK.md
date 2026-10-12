# Person 2 Milestone 2 — complete WSL runbook

For the shortest VS Code verification route, start with
[LOCAL_ACCEPTANCE.md](LOCAL_ACCEPTANCE.md). Capture the environment first, then
prove the service locally before following this runbook's commit/push section.

For the already verified v0.2.3 installation, use
[GROUNDING_UPDATE_v024.md](GROUNDING_UPDATE_v024.md): sync the existing host model
extra, test, rebuild RAG only and send the unchanged request once. The new review
stage needs no source preparation, reindex, embedding or Chroma changes.

## What this service delivers

Your part is the retrieval and explanation layer. It reads actual Title 63 PDFs,
keeps section and source metadata, optionally adds historical permit records,
builds a persistent Chroma index using `gemini-embedding-001`, and sends retrieved
evidence plus the producer's model result to Gemini. Each query produces an
inspectable trace of the request, retrieval, prompt, response and checks.

The code was adapted to the attached snapshot of
`https://github.com/JussanN/ac215_LandmarkersAI`, captured 2026-10-10:

| Component | Snapshot examined | Consequence for this service |
| --- | --- | --- |
| `main` | `331baa0aaeb486db6edd266d9822971b81efe296` | Separate environments; reuse the producer's preparation/model contract. |
| `data-ingestion` | `8942684602b2a313d3c472cac5c7b3308868ba6b` | Use actual source provenance; raw datasets were excluded from the ZIP. |
| `rag_service` | `b2e692a5d4ceac185ce080f7d4a36579fd0f3a49` | Keep the existing teammate service intact and add this sibling directory. |
| `ui-test` | `1e9d844ac3fb2a2f4bede8d471660dafeac29913` | The UI is a static preview; it does not already call this API. |

The active model in the supplied main branch is calibrated **CatBoost**, not the
earlier proposed XGBoost design. Its output estimates the **Commission review
pathway**, not approval or rejection. Preserve `commission_probability`, the
producer's threshold, operating mode and version fields. Do not apply a new 0.5
threshold. The optional adapter calculates genuine local CatBoost SHAP only when
the trained bundle is available; otherwise no SHAP values are manufactured.

## 1. Make a separate branch in Jussan's repository

These commands run in the **Ubuntu/WSL terminal**, not Windows PowerShell. Git,
Python 3.12 and uv are prerequisites. Docker is needed only for the container
section. Use a fresh checkout so you do not disturb work in your existing folder.

```bash
mkdir -p ~/projects
cd ~/projects
git clone https://github.com/JussanN/ac215_LandmarkersAI.git ac215_LandmarkersAI-person2
cd ac215_LandmarkersAI-person2
git fetch origin
git switch -c service/person2-rag-m2 origin/main
git status --short
```

If that target directory already exists, choose a different fresh directory name.
Do not delete or reset an existing checkout to make these commands work. This
branch starts from the current remote main; the hashes above record the code that
was available for this package, so inspect teammate changes since the snapshot.

Extract the delivered ZIP into a folder of your choice. Set `PACKAGE_DIR` to the
folder that contains `repo_overlay`. For example, after extracting it in Windows
Downloads, change the example path to your actual extracted folder:

```bash
PACKAGE_DIR=/mnt/c/Users/phuon/Downloads/Landmarkers_Person2_Milestone2
test -d "$PACKAGE_DIR/repo_overlay/services/rag_service_person2"
cp -a "$PACKAGE_DIR/repo_overlay/services/rag_service_person2" services/
mkdir -p .github/workflows
cp "$PACKAGE_DIR/repo_overlay/.github/workflows/person2-rag.yml" .github/workflows/
git status --short
```

If `test` fails, correct `PACKAGE_DIR` before running the copy commands. This is a
new service folder. If your checkout already contains it, compare the files first
instead of blindly overwriting existing work.

## 2. Install and run the offline checks

```bash
cd services/rag_service_person2
uv --version
uv sync --locked --group dev --python 3.12
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
uv run --no-sync landmarkers-rag demo
```

The lockfile was generated with uv 0.12.23; the Dockerfile and CI use that version.
An older uv that cannot read the lockfile needs updating. The first `uv sync`
downloads packages, so offline here means **no Gemini, external source or trained
model calls during tests/demo**, not an installation that needs no internet.

The demo creates explicitly fictional material in its own demo data directory,
uses deterministic hash embeddings, stores vectors in local persistent Chroma,
and returns source excerpts. It does not prove Gemini generation quality, actual
Title 63 coverage, regulatory applicability or the trained model's accuracy.

Read the paths printed by the demo and inspect `var/demo/response.json`,
`var/demo/active_index.json` and the trace it created. Do not put fictional demo output into a submission as though it
were a real regulatory example. The main service rejects fixture chunks unless
`ALLOW_FIXTURE=true` is explicitly enabled.

## 3. Configure Gemini privately

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

For the Gemini Developer API, set **one** of `GEMINI_API_KEY` or `GOOGLE_API_KEY`
to your own key. `GEMINI_API_KEY` takes precedence when both are set. Keep
`GOOGLE_API_MODE=developer`. Do not paste keys into chat, source files, commands
that enter shell history, screenshots, or git commits.

The default embedding settings are `gemini-embedding-001`, 768 dimensions, document
task `RETRIEVAL_DOCUMENT`, query task `RETRIEVAL_QUERY`, and L2 normalization. The
generation default matches the teammate setting, `gemini-3.1-flash-lite`; change
`GENERATIVE_MODEL` if the model is unavailable to your account or selected region.
Model access, quotas and billing require a real authenticated run to verify.

Every local command below uses `uv run --env-file .env`. uv does not automatically
load this file merely because it exists. Plain `pytest` and the demo do not need
credentials. Compose loads `.env` through `env_file`.

## 4. Obtain the real sources and prepare the corpus

The ZIP excludes the real Title 63 PDFs, permit/building datasets, model bundle,
credentials and execution logs. The source code cannot reconstruct those files.
Obtain the source documents and dataset versions used by your team, along with
their actual source URLs and retrieval dates.

```bash
mkdir -p input-datasets
cp sources.example.json sources.json
nano sources.json
```

Place your files under `input-datasets/`. In `sources.json`, use a `sources` list:

| Field | Meaning |
| --- | --- |
| `kind` | `rule` for a PDF or `permit` for a supported CSV. |
| `path` | Path relative to `sources.json`, for example `input-datasets/title63.pdf`. |
| `source_id` | Your stable, unique source/version label. |
| `source_url` | Actual HTTP(S) source URL for the PDF or dataset. |
| `retrieved_at` | Actual timezone-aware retrieval timestamp, such as `2026-10-10T19:00:00Z` only if that is when you retrieved it. |
| `effective_date` | Optional verified `YYYY-MM-DD` date for a rule document; omit when unknown. |
| `max_rows` | Optional permit-row cap for an initial smoke run; omit for the full selected CSV. |

Remove an example permit source if you only have the PDF. At least one rule source
is required. Do not use a guessed effective date: it is stored for provenance,
and this version does **not** select legally applicable rules by project date.

```bash
uv run --no-sync --env-file .env landmarkers-rag prepare --config sources.json
uv run --no-sync python -m json.tool var/coverage.json
```

`prepare` writes `var/corpus.jsonl` and `var/coverage.json` without calling Gemini.
The rule extractor preserves section identifiers, 1-based physical PDF pages,
source hashes and URLs, and reports skipped/empty pages and extraction coverage.
CSV ingestion records the selected source and any exclusions in the coverage
report. Review that report and inspect extracted chunks against the original PDF
before indexing. Tables, unusual heading layouts and scanned pages may need source
cleanup or OCR; this extractor does not perform OCR. Automated extraction is not
a completeness certification.

When examining a chunk, confirm: correct section number; readable substantive
text; correct PDF pages; correct source URL; and no table-of-contents-only text.
If the coverage report says no usable rule sections were extracted, resolve that
input problem instead of indexing placeholder text.

## 5. Build the real vector index

Once `.env`, `sources.json`, the real inputs and your request are ready, use this
single command for the complete Person 2 preparation → indexing → query path:

```bash
uv run --no-sync --env-file .env landmarkers-rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
```

It writes `var/pipeline-response.json` and
`var/pipeline-response.pipeline.json`, with the query trace under `var/traces/`.
The command waits a bounded time for a configured Chroma server, then fails if the
dependency is still unavailable. It does not start an HTTP server or run the other
teammates' components. The individual commands below remain useful for inspecting
or debugging each stage; after a successful pipeline, do not rerun stages merely
to duplicate the same proof.

```bash
uv run --no-sync --env-file .env landmarkers-rag index
```

This command makes paid/quota-limited embedding calls for uncached real text.
The index records the indexed corpus/embedding identity and rejects incompatible
embedding settings, dimensions or backends. The active snapshot remains the last
successfully indexed corpus until a new index is activated. A local
embedding cache avoids re-embedding unchanged text with the same settings.
Restart the API after activating a new index so it loads that snapshot.
Re-run `prepare` and `index` after changing the source corpus; re-index after
changing embedding settings. Hash/demo embeddings and Gemini embeddings are
separate and are not interchangeable.

For an initial functional check, use a small genuine source set and a modest
permit `max_rows`. A successful small run is not evidence that the complete
dataset has been ingested.

## 6. Query and inspect the exact evidence trail

Open `examples/query.json` and replace its proposed work and property context
with the test scenario you actually intend to run. Supply no `prediction` until
you have a genuine producer result. User-provided property details are treated as
unverified context.

```bash
uv run --no-sync --env-file .env landmarkers-rag query --request examples/query.json --output var/response.json
uv run --no-sync python -m json.tool var/response.json
```

Responses include `trace_id`, `status`, final `answer`, `model_screening`,
`property_screening`, `grounding_review`, `evidence`, `validation`, `warnings`,
aggregate `usage`, `usage_by_stage`, `latency_ms`, and `versions`. Generated
answers are separate from supplied model and property lookup data. Each evidence item includes
its chunk ID and provenance; each substantive claim/recommendation must cite
retrieved IDs. The service checks citation existence and evidence type, but this
does not establish semantic entailment or legal applicability.

Version 0.2.4 adds one structured Gemini review call for a nonempty draft. It
checks all items and cited quotes, withholds failed items and preserves retained
claims unchanged. A technical review failure returns no generated claims with
`insufficient_context`; filtered answers use `needs_information`. Empty drafts
skip that call. Review status/counts/reason codes are not a semantic guarantee:
`manual_review_required=true` and `semantic_verification=false`. See the upgrade
guide for exact response meanings and the pending live verification.

Trace files are written under `var/traces/` as `<trace_id>_<uuid>.json`. To list them:

```bash
uv run --no-sync python -c 'from pathlib import Path; print("\n".join(str(p) for p in sorted(Path("var/traces").glob("*.json"))))'
```

Open the trace corresponding to `trace_id`. With `TRACE_MODE=full`, it shows the
query, retrieved evidence, exact drafting prompt, original `raw_response`,
`draft_answer`, reviewer `grounding_audit` and final `response`. `usage_by_stage`
separates drafting and review usage. Use
`TRACE_MODE=metadata` when full query/property text should not be retained, but
then you do not have the full prompt trail required for that demonstration.
The service redacts common credential patterns; this is not a guarantee that
arbitrary sensitive text is removed. Inspect logs before sharing them.

Nearest-neighbor retrieval always returns the closest available items. Similarity
scores are not calibrated relevance/confidence scores, and there is no validated
relevance cutoff in this milestone version. Gemini can report missing information
or insufficient context; a valid citation still requires human review of whether
the text supports the claim. Historical permits never establish automatic
eligibility, a binding precedent or approval probability.

## 7. Run the HTTP service and connect another service

```bash
uv run --no-sync --env-file .env landmarkers-rag serve --host 127.0.0.1 --port 8002
```

Keep that terminal open. In a second WSL terminal:

```bash
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/health
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/ready
```

The GET probes retry startup connection resets and other transient failures within
a bounded window. The following POST commands are not automatically retried.
`/health` means the process responds. `/ready` checks whether the prepared index
is usable; it does not prove current rules, Gemini account access or generation
quality. Interactive request/response documentation is at
`http://127.0.0.1:8002/docs`.

From this service directory in that second terminal:

```bash
curl --fail-with-body http://127.0.0.1:8002/retrieve \
  -H 'Content-Type: application/json' \
  --data-binary @examples/query.json
curl --fail-with-body http://127.0.0.1:8002/query \
  -H 'Content-Type: application/json' \
  --data-binary @examples/query.json
```

Both POST endpoints accept the documented `QueryRequest`: `query`, optional
`property_context`, optional producer `prediction`, `top_k_rules`, and
`top_k_permits`. `/retrieve` exposes retrieval; `/query` adds synthesis and trace
capture. API validation rejects invalid model fields and contradictory
probability/threshold/pathway combinations rather than inventing defaults.

The supplied `ui-test` branch's chat function currently displays placeholder
text. Person 3 must replace that handler with a POST to this API and render cited
evidence, the separate screening result, limitations and missing-information
questions. The default CORS origins allow the team's port-8080 local UI; adjust
`CORS_ORIGINS` to the exact origin being used. CORS is not authentication. The
Compose bindings below restrict the prototype ports to localhost; do not expose
this unauthenticated development service directly to the public internet.

The planned Person 4 `/chat` contract is a team integration task. This service
implements `/query`; it does not expose `/chat`. Agree whether Person 4's backend
will call `/query` and map its result or whether the shared contract will change.
Keep that mapping explicit when connecting the UI.

## 8. Obtain Person 1 output and optional real SHAP factors

There are two integration options:

1. Person 1 sends a genuine predictor result; include it in the request's
   `prediction` field using the schema in `/docs`.
2. Use this package's optional local `predict` adapter against the **full** team
   checkout and the versioned trained model bundle.

The adapter reuses `data.preparation.prepare_proposal` and
`modeling.predictor.PathwayPredictor`. It needs the producer's preparation code,
prepared building CSV, GeoSearch connectivity and model runtime dependencies. The
context ZIP excludes some of those inputs. The expected bundle contains
`model.cbm`, `calibrator.pkl`, `model_metadata.json`, `feature_schema.json`,
`thresholds.json` and `prototype_config.json`. Obtain the team's existing bundle;
this RAG task does not require retraining it.

See [TEAM_INTEGRATION.md](TEAM_INTEGRATION.md) for the full producer contract.
Install the optional locked model runtime from the repository root, then run the
adapter (replace the example address/work with your team's reviewed scenario):

```bash
cd ../..
uv sync --project services/rag_service_person2 --locked --extra modeling --group dev
uv run --project services/rag_service_person2 --no-sync landmarkers-rag predict \
  --repo-root . \
  --bundle artifacts/models/lpc_pathway/prototype-2025-v1 \
  --address "420 West 45th St, New York, NY" \
  --work "Repair existing windows while retaining their historic configuration" \
  --operating-mode BALANCED \
  --include-shap \
  --output services/rag_service_person2/var/request.json
cd services/rag_service_person2
uv run --no-sync --env-file .env landmarkers-rag query --request var/request.json --output var/model_response.json
```

The optional extra installs CatBoost, pandas and scikit-learn. Check the full
producer's preparation dependencies and training/bundle dependency versions;
serialized calibrator compatibility has not been verified against a real bundle
here. Install any missing preparation dependencies in the same environment before
claiming integration. The Docker RAG image does not include this optional model
runtime; it accepts an upstream prediction in a request.

Run inference from the team repository root because the
producer's preparation helper may use relative paths. A missing bundle, missing
dataset, failed address lookup or schema mismatch is an integration failure to
resolve, not a reason to substitute a canned probability.

When SHAP is enabled, contributions describe associations on the **uncalibrated
CatBoost raw-margin scale**. They are not probability-point changes, causes,
regulatory reasons or exact decompositions of the calibrated probability. Keep
the explanation scale and producer metadata alongside the factors.

## 9. Run the same service with Docker and a Chroma container

Return to `services/rag_service_person2`. Complete the `.env`, real source files
and `sources.json` steps first. This deployment uses host port **8002** for RAG
and **8003** for Chroma, so it can coexist with teammates' port-8000 services.

For your current Vertex workflow, first complete the ADC override in section 10.
Every command below uses the base file plus `compose.vertex.local.yaml`. For the
Developer API, omit the Vertex `-f` argument and use your API key configuration.
Do not include `var/compose.chroma-recovery.yaml` in these new commands.

Both services now build from the same locked Dockerfile with independently
managed Compose image names. Chroma has its own CLI entrypoint and Docker init
process; it does not need the old prebuilt Chroma image or an existing RAG image
tag. The project remains `landmarkers-person2`, preserving named-volume identity.

On a fresh checkout or after updating the build inputs, build **both** service
images explicitly. This setup step does not ingest sources or call Gemini:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml build chroma
docker compose -f compose.yaml -f compose.vertex.local.yaml build rag
```

After that build prerequisite, run the complete Person 2 pipeline with one command:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml run --build --rm -v "$PWD/sources.json:/app/sources.json:ro" rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
```

Compose starts Chroma and waits for its heartbeat health check before starting
RAG. The pipeline additionally has a bounded Chroma-readiness check. The named RAG volume retains the response and pipeline report after the
one-off container exits. Inspect the report without starting the API:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml run --rm --entrypoint python rag -m json.tool /app/var/pipeline-response.pipeline.json
```

This proves the Person 2 service slice when it actually succeeds on real inputs.
The team still needs a combined pipeline and the UI/backend handoff. The team's
integration owner can include this service in the shared Compose setup. For
diagnosis or separate stage screenshots, the equivalent step-by-step commands
follow; you do not need to repeat a successful pipeline to use the service.

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml build chroma
docker compose -f compose.yaml -f compose.vertex.local.yaml build rag
docker compose -f compose.yaml -f compose.vertex.local.yaml up -d chroma
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8003/api/v2/heartbeat
```

If the first heartbeat is not ready, inspect `docker compose -f compose.yaml -f compose.vertex.local.yaml logs chroma` and
retry once the container is healthy. The configured `service_healthy` dependency
waits for this heartbeat. RAG’s own `/health` check tests API process liveness;
use `/ready` to check the active index. A one-off pipeline command does not run
an API server, so its success is determined by the exit result and run report.

The input folder is mounted read-only. Mount the source manifest explicitly for
the preparation command:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml run --rm -v "$PWD/sources.json:/app/sources.json:ro" rag prepare --config sources.json
docker compose -f compose.yaml -f compose.vertex.local.yaml run --rm rag index
docker compose -f compose.yaml -f compose.vertex.local.yaml run --rm rag query --request examples/query.json --output var/response.json
docker compose -f compose.yaml -f compose.vertex.local.yaml up -d --build --force-recreate rag
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/ready
```

Keep paths in the mounted manifest relative to its folder, for example
`input-datasets/title63.pdf`, so they resolve inside the container. Host absolute
paths such as `/mnt/c/...` are not available inside the image unless explicitly
mounted. `sources.json`, real data, keys, caches and logs are excluded from the
Docker build context.

Named volumes persist the Chroma database (`chroma_data`, mounted at `/data`) and
RAG corpus, cache and traces (`rag_data`, mounted at `/app/var`). The embedding
cache is `/app/var/embedding_cache.sqlite3`. Rebuilds and container recreation
retain these volumes; unchanged texts with the same embedding settings can reuse
their cached vectors. These are separate from the host's local `var/`. To inspect a container-created artifact:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml exec rag python -m json.tool /app/var/coverage.json
docker compose -f compose.yaml -f compose.vertex.local.yaml exec rag python -m json.tool /app/var/response.json
mkdir -p var/docker-evidence
docker compose -f compose.yaml -f compose.vertex.local.yaml cp rag:/app/var/traces var/docker-evidence/
docker compose -f compose.yaml -f compose.vertex.local.yaml logs --tail=80 rag
```

If you need a modified request inside the container, mount it explicitly:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml run --rm -v "$PWD/examples/query.json:/app/request.json:ro" rag query --request /app/request.json --output var/response.json
```

`docker compose -f compose.yaml -f compose.vertex.local.yaml down` stops the containers and retains named volumes. Do not add
`--volumes` unless you intentionally want to delete their persistent data. This
runbook does not require deleting volumes or resetting a database.

For a parser update that changes extracted text, run the pipeline again: it prepares the corrected corpus
and indexes a new snapshot when its content changes. Changed text needs new
embeddings; matching cache entries remain reusable. Then recreate/restart the
RAG API so its in-memory retriever loads the new active manifest. Do not force a
349-chunk count: that was the earlier run, and corrected parsing may change it.

The user's 0.2.2 container pipeline/API passed using the temporary recovery
configuration. The user subsequently completed the 0.2.3 source-built Chroma,
Docker pipeline and API checks with 349 real rule chunks and Gemini, using only
the base and Vertex override files. See [LIVE_ACCEPTANCE_v023.md](LIVE_ACCEPTANCE_v023.md)
for run identities and the unresolved answer-faithfulness finding. Keep both
versions' evidence. A documentation-only update needs no rebuild or paid query.
The current v0.2.4 grounding update is a runtime change: use its RAG-only rebuild
and single API retest, while preserving this already verified Chroma/index setup.

## 10. Optional Vertex AI authentication

Use this section only if your team intends to call Gemini through its GCP project.
Configure Application Default Credentials in WSL, enable the appropriate project
services and ensure your account has the permissions your project requires. Then
edit `.env`:

```dotenv
GOOGLE_API_MODE=vertex
GOOGLE_API_KEY=
GEMINI_API_KEY=
GCP_PROJECT=YOUR_ACTUAL_PROJECT_ID
GCP_LOCATION=global
EMBEDDING_LOCATION=us-central1
```

The embedding and generation locations are separate because model availability
can differ. Confirm the chosen models are available in those locations for your
project. For local uv commands, ADC can come from `gcloud auth application-default
login` or an appropriate existing credential configuration. Never commit the ADC
file or a service-account key.

For Docker, a host credential file is not automatically inside the container.
Create the ignored `compose.vertex.local.yaml` using the portable WSL home path
below. `${HOME}` is expanded by Compose from the shell where you run it; do not
redefine HOME in `.env`. If your ADC is stored elsewhere, use its actual absolute
path. Check the file exists without displaying its contents:

```bash
test -f "$HOME/.config/gcloud/application_default_credentials.json"
```

Use this override (or update the equivalent entries in your existing one):

```yaml
services:
  rag:
    environment:
      GOOGLE_APPLICATION_CREDENTIALS: /run/google/adc.json
    volumes:
      - type: bind
        source: ${HOME}/.config/gcloud/application_default_credentials.json
        target: /run/google/adc.json
        read_only: true
        bind:
          create_host_path: false
```

For every Vertex container command, use both files:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml config --quiet
docker compose -f compose.yaml -f compose.vertex.local.yaml build chroma rag
docker compose -f compose.yaml -f compose.vertex.local.yaml run --build --rm -v "$PWD/sources.json:/app/sources.json:ro" rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
docker compose -f compose.yaml -f compose.vertex.local.yaml up -d --build --force-recreate rag
docker compose -f compose.yaml -f compose.vertex.local.yaml ps
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/health
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/ready
```

Use the same two `-f` options for prepare/query/log commands when this override
is required. Credentials are mounted read-only only into RAG, never copied into
the image or mounted into Chroma. Keep `GOOGLE_API_MODE=vertex` and both API-key
fields blank. The old ignored recovery file can remain on disk, but should not
appear in the commands. Use `config --quiet` for structural validation; printing
the full resolved Compose config can expose `.env` values.

## 11. Evaluate and collect milestone evidence

Copy `eval/benchmark.template.jsonl` to `eval/benchmark.jsonl`, and construct a
benchmark from real rule questions and human-reviewed expected sources. Each
line is one JSON object. Keep development and evaluation
questions distinct. A benchmark made from fictional demo text proves plumbing,
not real retrieval quality.

```bash
cp eval/benchmark.template.jsonl eval/benchmark.jsonl
nano eval/benchmark.jsonl
uv run --no-sync --env-file .env landmarkers-rag evaluate --benchmark eval/benchmark.jsonl --output var/evaluation.json
```

The template intentionally has `reviewed=false` and placeholder chunk IDs, so it
cannot produce evaluation scores unchanged. Choose expected sources by reading
the original documents independently of the retriever's output, then map them to
actual `chunk_id` values from `var/corpus.jsonl`. Fill `expected_chunk_ids`, the
reviewer's identifier and `reviewed=true` only after review. Every expected ID must
exist in the active corpus. The evaluator measures hit rate, required-evidence
recall and retrieval latency; it does not call Gemini or measure generation
faithfulness, approval accuracy, legal applicability or abstention quality.

Use the benchmark file you actually created if its path differs. Do not claim
scores for a benchmark that has not been run on the real selected corpus. Review
retrieved passages and generated claims manually in addition to automated checks;
syntactically valid citations do not establish faithful reasoning.

Prepare this evidence for Deliverable 3:

| Required task | Show the reviewer |
| --- | --- |
| Section-aware Title 63 preparation | Real source manifest, corpus excerpt, original PDF section/pages and reviewed coverage report. |
| Vector database and embeddings | Chroma container/local persistence, index metadata and Gemini document/query embedding settings. |
| Person 1 integration | Real prediction payload with its version, threshold and operating mode; SHAP only if actually computed. |
| Gemini risk explanation/conditional next steps | Real query result with supporting passages, citations and missing facts; pathway screening shown separately. |
| End-to-end retrieval logs | A reviewed full trace showing query → retrieval → prompt → response, plus error/abstention examples. |
| Evaluation | Real benchmark specification, evaluation output and a concise manual citation/faithfulness review. |

The generated `var/` folder is ignored by git. Copy only intentionally reviewed,
redacted evidence into the agreed course-submission location. Keep API keys,
private user/property data and full raw datasets out of screenshots and commits.

## 12. Commit and push only your new branch

Complete the relevant checks in [LOCAL_ACCEPTANCE.md](LOCAL_ACCEPTANCE.md) first.
If a real-data, model, Gemini or container check is blocked, record exactly what
is missing; passing unit tests alone does not prove that blocked path works.

After executable code changes, run the offline checks from the service folder:

```bash
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
```

For documentation-only changes after successful tests, review the documentation
without rerunning the suite or rebuilding images. From the repository root:

```bash
git status --short
git add services/rag_service_person2 .github/workflows/person2-rag.yml
git diff --cached --stat
git diff --cached --name-only
git diff --cached --check
git diff --cached
```

Verify the staged paths contain this service and its CI workflow, with no `.env`,
raw datasets, model bundle, `var/`, or credentials. Then:

```bash
git commit -m "Add Person 2 Milestone 2 retrieval and Gemini service"
git push -u origin service/person2-rag-m2
```

This requires write access to Jussan's repository. If GitHub rejects the push for
permission reasons, ask Jussan to grant repository access or use your own fork
and open a pull request targeting the team repository. Do not force-push or change
someone else's branch. Open the pull request with the actual validation results
and explicitly list any missing real-data/Gemini/model checks.

## Troubleshooting

| Symptom | Next check |
| --- | --- |
| `uv sync --locked` rejects the lockfile | Check uv version; use 0.12.23 and Python 3.12 before changing dependencies. |
| Missing API key | Local commands need `--env-file .env`; Developer API and Vertex use different credential paths. |
| Model unavailable / permission / quota error | Confirm API mode, account/project, model name, region and available quota; inspect the safe error and trace ID. |
| `/ready` fails or query says index unavailable | Run prepare then index with the same `RAG_DATA_DIR`, corpus and embedding settings as the server. |
| Corpus identity mismatch after edits | Prepare and re-index the intended corpus; do not reuse an incompatible index. |
| PDF has no recognized sections | Inspect text extraction and section headings; scanned PDFs require OCR outside this service. |
| CSV fields unsupported or rows skipped | Compare actual CSV headers and the parser's coverage report; do not silently map unrelated fields. |
| Person 1 model adapter fails | Use the full repo, existing complete model bundle and building CSV; run from repo root and check GeoSearch. |
| Browser request blocked by CORS | Set the exact UI origin in `CORS_ORIGINS`, restart the service and confirm host/port. |
| Container cannot find a source | Use paths relative to the mounted `sources.json`; ensure files are under `input-datasets/`. |
| Chroma starts from the old failing image | Use the updated base Compose file, omit the recovery override, build both services, and inspect `docker compose ... ps`; retain named volumes. |
| Local logs differ from Docker logs | Host local `var/` and Compose's named `rag_data` volume are separate stores. |
| Apparently relevant citations but wrong explanation | Review the cited passage itself; deterministic citation checks do not prove semantic support. |

## Data versioning handoff

This service records source SHA-256 values, extractor version and the active
corpus/embedding fingerprint. The team already uses DVC at repository level.
Keep those local snapshot identities with the run evidence. Setting up a DVC
remote is an optional team workflow choice, not a prerequisite for these local
acceptance checks; see the linked course scope in LOCAL_ACCEPTANCE.md.
If the team wants to track your real local inputs and extracted outputs, run
these from the repository root using the team's configured DVC environment:

```bash
dvc add services/rag_service_person2/input-datasets
dvc add services/rag_service_person2/var/corpus.jsonl
dvc add services/rag_service_person2/var/coverage.json
```

Keep the resulting `.dvc` metadata alongside the code using the team's versioning
conventions. DVC pointer files are not the data; teammates still need access to
the matching cache/remote. Do not run `dvc push` until the team has configured and
verified its intended remote. This package does not configure a cloud remote or
version user traces, credentials, live Chroma files or trained-model artifacts.

Because `var/` is ignored, explicitly stage only these two small DVC pointer
files (never force-add the whole `var/` directory):

```bash
git add services/rag_service_person2/input-datasets.dvc
git add -f services/rag_service_person2/var/corpus.jsonl.dvc services/rag_service_person2/var/coverage.json.dvc
```
