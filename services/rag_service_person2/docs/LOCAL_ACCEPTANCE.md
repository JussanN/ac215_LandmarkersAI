# Prove Person 2 locally in VS Code before pushing

These checks separate runnable code, real retrieval, real Gemini output and real
model integration. Run them in VS Code's **WSL terminal**. Keep this service on
your new branch; no GitHub push is needed to do the checks. Setup and recovery
details are in [RUNBOOK.md](RUNBOOK.md).

The user's v0.2.3 execution checks are now complete as recorded below and in
[LIVE_ACCEPTANCE_v023.md](LIVE_ACCEPTANCE_v023.md). The numbered sections are
reproduction and remaining-integration guidance. Version 0.2.4 changes the answer
path: follow [GROUNDING_UPDATE_v024.md](GROUNDING_UPDATE_v024.md) for offline checks,
a RAG-only rebuild and one controlled API retest using the existing request/index.
Do not rebuild Chroma or reindex for this update. Live v0.2.4 evidence is pending.

## Existing 0.2.2 evidence and completed 0.2.3 execution checks

The user's local 0.2.2 checks already established the following run evidence:

| Check | Observed result |
| --- | --- |
| Offline checks | 101 tests passed; Ruff passed. |
| Host live pipeline | Successful pipeline ID beginning `0f103…`, trace beginning `e2ff…` (abbreviated here). |
| Docker live pipeline | Pipeline `21ca0fb5f8b54320bda111c492244f61`; trace `c9cbf18396f0470e8f0c152c7477645a`; 17.785 seconds. |
| API health, readiness and query | Passed; query trace `6a5eccbf27544d79875bb060dc74a746`; 6.468 seconds. |
| Indexed inputs | 349 real rule chunks, zero permits, with Gemini generation. |

The container run used the base, temporary Chroma recovery and Vertex override
files. Source review was still marked unreviewed; one claim needed a scope
correction, and word fragments were found in extracted text. These successes
prove those execution paths, not complete regulatory accuracy or corpus quality.

Version 0.2.3 moves Chroma's working CLI-based startup into the default Compose
file and includes parser corrections. The user has now verified the default
configuration using the base and Vertex override, without the recovery file:

| Check | Observed v0.2.3 result |
| --- | --- |
| Offline checks | Ruff passed; 115 tests passed in 9.90 seconds. |
| Docker live pipeline | Run `0900161f847f486883163d5914de54fa`; trace `7231578445d0484f88a33cd45e0e476c`; 64.721 seconds. |
| API health, readiness and query | Passed; query trace `2af5180a61544075ab596a7b3cad8f71`; 7.611 seconds. |
| Indexed inputs | 349 real rule chunks, zero permits, with Gemini generation. |
| Source review | Still unreviewed; execution success does not certify source coverage or applicability. |
| Latest pre-staging git inventory | Exactly 38 expected untracked source/workflow files; `.env`, `sources.json`, `compose.vertex.local.yaml`, `var/` and `.venv/` ignored; `git ls-files` returned no files at those sensitive/local paths. |

**Semantic review has not passed.** Generated claim 4 expands a cited passage
about modified window openings to modified door openings; the cited passage
does not support that expansion. Claim 3 needs qualification of its examples.
The v0.2.3 prompt change did not eliminate the scope error. Keep these findings
with the successful execution traces instead of labeling the answer fully
faithful or the milestone complete.

Keep both versions' evidence and reuse the existing setup and persisted volumes.
A later v0.2.3 audit, `c62d737d868543c28a4bc7696252d0d9`, preserved all 34 supplied
SHAP factors in the request, prompt and response. The supplied Commission
probability, 1.0329866%, was below the 3.1401349% threshold with label `STAFF`.
That trace still showed a property-citation error in claim 1 and scope errors in
claim 2/recommendations; the payload handoff did not establish answer faithfulness.

The v0.2.4 reviewer adds coverage/quote checks and filters failed items. Its
`grounding_review` can report an automated pass, but `manual_review_required`
remains true and `semantic_verification` false. Fake-reviewer regression tests
check the implementation, not live semantic quality. Source review, live v0.2.4
verification, the reviewed benchmark and remaining UI/orchestrator integration
remain separate work. The detailed upgrade guide records the audit measurements.

## 1. Environment evidence for a new setup

Open the full team checkout in VS Code connected to WSL. In the terminal, enter
`services/rag_service_person2` and run:

```bash
pwd
git branch --show-current
git status --short
uv --version
python3 --version
docker --version
docker compose version
```

Send a screenshot showing the VS Code WSL indicator, service folder and this
output first. Hide unrelated private filenames if present. Do not open `.env` in
the screenshot. The intended branch is `service/person2-rag-m2`; the folder must
be inside the full `ac215_LandmarkersAI` checkout.

An unavailable Docker command does not prevent the Python checks below. It does
mean the container proof must wait until Docker Desktop's WSL integration or a
working WSL Docker engine is available. `python3` reports the system interpreter;
the next command creates the intended Python 3.12 project environment.

## 2. Code proof without a key

```bash
uv sync --locked --group dev --python 3.12
uv run --no-sync python --version
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
uv run --no-sync landmarkers-rag demo
```

Pass criteria: dependency installation and lint/tests exit successfully; the
demo writes a response and trace. Screenshot the terminal result and inspect
`var/demo/response.json`. Its fictional-source warning and `llm_called: false`
are expected. This is code/integration plumbing proof, not a real model or Gemini
demonstration. Do not present fixture probabilities, fixtures or fake test
producers as real team results.

## 3. Real PDF and Gemini proof in one local command

Complete the runbook's `.env` and source-manifest setup. You need an actual Title
63 text PDF, its real source metadata and working Gemini credentials. A genuine
permit CSV is optional for the first rule-only run. Edit `examples/query.json`
to ask a question supported by the selected PDF; omit `prediction` until you have
the producer's real output.

```bash
uv run --no-sync --env-file .env landmarkers-rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
uv run --no-sync python -m json.tool var/pipeline-response.pipeline.json
```

The command runs preparation, indexing and query synthesis. Inspect these files
in VS Code and take focused screenshots:

| Evidence | Pass criteria |
| --- | --- |
| `var/coverage.json` and original PDF | Extracted sections/pages match the real document; investigate skipped pages and extraction gaps. |
| `var/corpus.jsonl` | Real rule chunks carry source URL, hash, section and physical PDF pages; no fixture chunks. |
| `var/active_index.json` | Intended source/corpus identities and `gemini-embedding-001`/768-dimensional settings are recorded. |
| `var/pipeline-response.pipeline.json` | The run records successful preparation, indexing and query stages. |
| `var/pipeline-response.json` | `llm_called` is true; real evidence and citations are present; inspect `grounding_review`, final `answer`, separate model/property screening and `usage_by_stage`. Model is unavailable if none was supplied. |
| Matching `var/traces/<trace_id>_<uuid>.json` | With `TRACE_MODE=full`, contains request, retrieved passages, original draft, reviewer audit and final response. |

Check cited passages yourself: a valid ID does not prove a correct explanation.
An explicit missing-information/insufficient-context response can be appropriate;
an exception, fabricated authority or unsupported claim fails this review.
Record what was actually tested and the remaining source-coverage limits.

## 4. Real CatBoost and SHAP proof

This is the team's extended integration commitment. It requires Person 1's
trained bundle, full preparation code, prepared building data and a reviewed
proposal. Those inputs are excluded from the supplied ZIP.

The v0.2.3 live trace now proves propagation of the supplied 34-factor payload.
For v0.2.4, reuse `var/person1-request-v023.json` and confirm those fields remain
unchanged. The producer-generation steps below are for reproducing or changing
the upstream proposal; do not rerun them solely to compare the review update.

Follow [TEAM_INTEGRATION.md](TEAM_INTEGRATION.md) or runbook section 8 to install
the optional locked modeling dependencies and execute `landmarkers-rag predict`
with `--include-shap`. That command produces `var/request.json` from the actual
`prepare_proposal` and `PathwayPredictor` calls. From this service directory:

```bash
uv run --no-sync --env-file .env landmarkers-rag pipeline --config sources.json --request var/request.json --output var/model-pipeline-response.json
```

Pass criteria:

- `var/request.json` contains the actual producer probability, operating mode,
  threshold, model version and consistent pathway label.
- The response preserves those values in `model_screening.prediction`.
- `shap_factors` came from the loaded CatBoost model for this proposal, and the
  raw-margin scale plus baseline/reconstruction metadata are retained.
- The trace shows the same prediction and real retrieved rules in the Gemini
  input. The answer does not turn pathway probability into approval likelihood.

If source code, model files or prepared data are absent, mark **blocked: missing
Person 1 inputs**. Fake-producer unit tests do not complete this check. If your
current handoff only supplies an actual predictor result without SHAP, record
prediction integration as tested and SHAP integration as pending.

## 5. Container proof

This check passed for the recorded v0.2.3 run. The commands below are for a fresh
checkout. The current v0.2.4 upgrade uses the RAG-only procedure linked above;
it has no corpus/index/embedding/Chroma/dependency changes.

For the current Vertex ADC setup, keep the read-only home-relative override from
runbook section 10. With Docker running and `.env`, `sources.json` and
`input-datasets/` ready, use **only these two Compose files**:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml config --quiet
docker compose -f compose.yaml -f compose.vertex.local.yaml build chroma
docker compose -f compose.yaml -f compose.vertex.local.yaml build rag
docker compose -f compose.yaml -f compose.vertex.local.yaml run --build --rm -v "$PWD/sources.json:/app/sources.json:ro" rag pipeline --config sources.json --request examples/query.json --output var/pipeline-response.json
docker compose -f compose.yaml -f compose.vertex.local.yaml run --rm --entrypoint python rag -m json.tool /app/var/pipeline-response.pipeline.json
docker compose -f compose.yaml -f compose.vertex.local.yaml up -d --build --force-recreate rag
docker compose -f compose.yaml -f compose.vertex.local.yaml ps
```

The explicit image builds are the fresh-checkout/update prerequisite; build
Chroma and then RAG sequentially to limit peak disk usage after the observed
parallel-build disk-full failure. Both services are named explicitly so a missing
Chroma image does not depend on implicit build behavior.
The pipeline command then runs all Person 2 data/retrieval/generation stages.
For Developer API use, omit `-f compose.vertex.local.yaml`. The old ignored
`var/compose.chroma-recovery.yaml` may stay on disk but must be absent from these
commands. Both service images build from the checked-in Dockerfile and lockfile;
neither depends on a pre-existing local image tag. Chroma runs its installed CLI
with Docker's init process, and its heartbeat health check gates RAG startup.

Pass criteria: the pipeline exits successfully; its report and response show real
inputs reached retrieval and Gemini; both long-running services become healthy;
the API checks identify the installed release version and intended index. Capture
the terminal, report and Compose status. Keep the same project name and volumes:
the embedding cache in `rag_data` survives, so unchanged text can reuse embeddings.
Changed chunks require new embeddings/indexing, and recreating RAG reloads its
active manifest. Container files remain separate from host `var/`.

Inspect corrected chunks and cited source pages again, including the earlier
scope issue and word fragments. A successful new pipeline does not automatically
finish that source/answer review. A health check also does not prove Google
connectivity; the actual query and trace do.

This is one-command execution of **Person 2's service pipeline**. It does not
prove the team's property/model/API/UI containers work together. Person 3's
shared Compose/orchestration remains a separate integration task.

## 6. API proof and the Person 4 handoff

If section 5 started the container API, skip the following local server command
and use the HTTP checks. For a Python-only run, start it in one terminal:

```bash
uv run --no-sync --env-file .env landmarkers-rag serve --host 127.0.0.1 --port 8002
```

In a second terminal in this service directory:

```bash
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/health
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/ready
curl --fail-with-body http://127.0.0.1:8002/query \
  -H 'Content-Type: application/json' \
  --data-binary @examples/query.json
```

Only the GET health/readiness probes use bounded startup retries, including
connection-reset errors. The POST query is not retried and makes another Gemini
call. Pass criteria: valid HTTP response with the
same documented evidence/answer contract. For the full model path, use
`@var/request.json` instead. `/health` alone proves only process availability.

The current endpoint is **`POST /query`**. The proposed Person 4 interface is
**`/chat`**; an agreed backend mapping is still needed. Do not point the UI at a
nonexistent alias. A Swagger or curl success proves API function, while a real
UI action displaying that response proves the UI connection. Keep these results
separate in the handoff.

## Course scope and team commitments

The [official Milestone 2 page](https://harvard-iacs.github.io/2026-AC215/milestone2/)
requires reproducible containers, one-command end-to-end execution, data-version
identification, and an example retrieval flow for LLM teams. Snapshot/file versions
are acceptable; a DVC remote is not mandatory. The objectives permit a minimal
placeholder mock-up, but deliverables also request basic UI/backend interaction.
The final team submission uses the `milestone2` branch and its full commit hash,
due October 20, 2026 at 10:00 PM ET. This service branch is a contribution to that
submission, not the final team branch. A newer Canvas or instructor direction
should be checked if it differs; the older team note's 9:00 PM is not the current
public page's deadline.

For your own acceptance record, distinguish these additional commitments:

| Person 2/team commitment | Needed proof or outstanding owner |
| --- | --- |
| Real Title 63 extraction and retrieval | Checks 3 and 5, with source review and snapshot hashes. |
| Actual Gemini prompt/response logs | Check 3 full trace; record model/version and any unsupported-answer findings. |
| Real model probability and per-proposal SHAP | Check 4 with Person 1 artifacts; no synthetic substitutes. |
| Retrieval evaluation | Independently reviewed benchmark and recorded results; a template is not a completed evaluation. |
| `/chat` orchestration and UI connection | Agreed Person 4 mapping and actual UI interaction; not implemented by this service alone. |
| Whole-team startup | Person 3/shared integration pipeline that includes the agreed components. |

## Ready to push your service branch

The user's latest inventory check found the expected 38 untracked source/workflow
files and no tracked sensitive/local files. Preserve the ignore rules and review
the final staged filenames, including intentionally added acceptance documentation;
the historical inventory count is not a requirement to omit new documentation.

Record each check as **passed**, **failed** or **blocked**, with the tested Git
revision, source hashes, model/bundle versions and evidence filenames. Do not
claim the whole rubric is complete because the execution checks passed. Record
the faithfulness failure and remaining integration blockers, review/redact the
evidence, then use runbook section 12 to stage, review, commit and push only the
intended service files and workflow. Disclose those unresolved findings in the
pull request.
