# Person 2 — Milestone 2 RAG service

Independent service for LandmarkersAI: prepare section-aware Title 63 PDF chunks,
index rules and optional historical permits in Chroma, retrieve evidence, combine it
with the team's calibrated review-pathway prediction, and record the Gemini
draft/review prompts and responses with source citations.

The supplied snapshot's active model is **CatBoost**, with a calibrated Commission
review probability and an operating-mode threshold. This service accepts that
contract. It does not replace it with XGBoost or invent SHAP values. Historical
permits are supporting examples; only rule evidence can support rule statements.

This directory is a new sibling of `services/rag_service`. Its own `pyproject.toml`
and `uv.lock` preserve the team's independent-environment convention. The overlay
does not merge teammates' branches or change their services.

## Current local acceptance

Version **0.2.5** adds precise diagnostics for invalid grounding reviews. It
preserves the same publication checks and does not fix the known semantic
limitations. The isolated 100-permit pilot retrieved evidence successfully, but
its returned review omitted one required citation quote and spliced another
quote. All six draft items were withheld. Offline replay reproduces that result
with both failure codes; no additional Gemini request is needed to verify it.
See [PERMIT_PILOT_REVIEW_v025.md](docs/PERMIT_PILOT_REVIEW_v025.md) for the saved
failure, regression checks, and next quality work. Installing this source update
does not update an already running v0.2.4 Docker container.

Version **0.2.4** adds an automated review of generated claims and recommendations,
with exact item/quote checks and withholding of items flagged by those checks. Nonempty drafts use
one additional Gemini call. An automated pass still requires human review and is
not semantic verification. The user's live v0.2.4 replay is now complete: Ruff and
153 local tests passed, Docker/API readiness passed, and the reviewer call ran.
It published all six items, including scope/qualification problems identified by
an assistant audit of the supplied source text. This was not a completed human
review or legal determination. See
[LIVE_ACCEPTANCE_v024.md](docs/LIVE_ACCEPTANCE_v024.md) for metrics and findings,
and [GROUNDING_UPDATE_v024.md](docs/GROUNDING_UPDATE_v024.md) for the design.

The user's v0.2.3 local checks passed Ruff and **115 tests in 9.90 seconds**,
then completed the Docker pipeline and API health/readiness/query checks with
349 real rule chunks, zero permits and Gemini generation. See
[LIVE_ACCEPTANCE_v023.md](docs/LIVE_ACCEPTANCE_v023.md) for the recorded runs and
[LOCAL_ACCEPTANCE.md](docs/LOCAL_ACCEPTANCE.md) for the repeatable checks.

**The historical v0.2.3 answers did not pass faithfulness review.** Claim 4 expanded a cited
modified-window passage to modified-door work; the citation does not support that
expansion. Claim 3 also needs its examples qualified. The v0.2.3 prompt change did
not eliminate the scope error, and source review remains unreviewed. Execution
success is not a semantic or complete milestone pass.

The later v0.2.3 supplied-model audit preserved 34 SHAP factors across the
request, prompt and response, while showing another property-citation/scope
failure. The v0.2.4 run verified the new stage's execution and exact preservation
of the prediction, 34 SHAP factors and property payload, but exposed reviewer
false positives. Original source review remains unreviewed; semantic quality has
not passed a human review or an independent benchmark.

An earlier user-reported pre-staging inventory contained exactly 38 expected
untracked source/workflow files. Sensitive/local paths were ignored and no files
were tracked at those paths. Review the final documentation changes and staged
diff before pushing. New review code/tests/documentation change that historical
file count. Preserve the original response/trace and freeze this auditable M2
prototype for branch review with its known limits. The historical v0.2.4
acceptance documentation required no source patch or paid query; the current
v0.2.5 diagnostic source update is described separately above.

## First run without credentials

From this directory, with Python 3.12 and uv installed:

```bash
uv sync --locked --group dev
uv run --no-sync pytest -q
uv run --no-sync landmarkers-rag demo
```

`demo` uses fictional fixtures, hash-based embeddings and extractive answers. It
does not call Gemini and cannot demonstrate real regulatory or model performance.

For real inputs, copy `.env.example` to `.env`, provide credentials privately,
copy `sources.example.json` to `sources.json`, and fill it with your actual PDF/CSV
paths and provenance before running:

```bash
uv run --no-sync --env-file .env landmarkers-rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
uv run --no-sync --env-file .env landmarkers-rag serve --host 127.0.0.1 --port 8002
```

`pipeline` runs preparation, indexing and the query in order. It saves the response
and `var/pipeline-response.pipeline.json`; the query trace records the retrieved
evidence and Gemini call. To run the same Person 2 pipeline in containers with
Chroma, after configuring `.env`, the source manifest and input files, explicitly
build both images on a fresh checkout or after changes that require both images.
Build them sequentially to limit peak disk usage, then run the complete pipeline.
These are fresh-install reproduction instructions. The user's v0.2.4 installation
has completed its execution checks; the v0.2.5 diagnostic replay is offline and
does not require rebuilding, reindexing, or another paid query:

```bash
docker compose build chroma
docker compose build rag
docker compose run --build --rm -v "$PWD/sources.json:/app/sources.json:ro" rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
```

For a fresh **Vertex ADC** installation, use the read-only
`compose.vertex.local.yaml` from runbook section 10 and use both files:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml build chroma
docker compose -f compose.yaml -f compose.vertex.local.yaml build rag
docker compose -f compose.yaml -f compose.vertex.local.yaml run --build --rm -v "$PWD/sources.json:/app/sources.json:ro" rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
docker compose -f compose.yaml -f compose.vertex.local.yaml up -d --build --force-recreate rag
```

Version 0.2.3 builds both services from this Dockerfile and locked environment.
Chroma runs in its own container through `/app/.venv/bin/chroma`; no prebuilt RAG
image tag or local recovery override is required. Health checks gate RAG startup
on Chroma availability. Keep the same project name and named volumes to retain
the database and embedding cache. Parser changes require the pipeline to prepare
and index the corrected corpus; do not delete volumes to apply them.

Your 0.2.2 container pipeline/API run succeeded with 349 real rule chunks and
Gemini using the temporary Chroma recovery override. The default 0.2.3 Compose
configuration has now also passed the user's container and API execution checks.
Keep each run's evidence under its own version. Leave
the ignored `var/compose.chroma-recovery.yaml` as a record if useful, but omit it
from the new commands. The observed v0.2.3 corpus also contained 349 chunks;
future source/parser changes may produce a different count.

This is the Person 2 service pipeline. This audit does not verify Nick's shared
orchestration work or the team's UI connection. The current endpoint is
`POST /query`; the planned Person 4 `/chat` interface needs an agreed adapter.
The supplied Person 1/34-factor SHAP handoff has been observed in a live trace;
broader producer/lookup orchestration and an independently reviewed retrieval
and faithfulness benchmark remain outstanding.

The original team snapshot excluded real PDFs, datasets, credentials, trained
model artifacts and run logs. The observed rule-only runs used the user's local
inputs; the remaining integrations still need their actual producer artifacts.
See [the complete WSL runbook](docs/RUNBOOK.md) for branch creation, every command,
the separate model adapter, Docker, evidence capture and troubleshooting.
