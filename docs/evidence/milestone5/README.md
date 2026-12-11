# Milestone 5 evidence

## Kubernetes scaling

- [Completed GKE 1 → 2 → 1 demonstration](gke-scale-20261209T024303Z.txt): scale-up reached two Ready pods. The script then stopped because the local release bundle's Git SHA did not match the checkout. Manual scale-down restored one Ready pod; the commands and resulting state are recorded in the log.

The log supplies the 1 → 2 → 1 commands and Ready counts. Its API verification stopped at the release-bundle SHA check, so it does not demonstrate a successful API check at both replica counts.

## Main-merge deployment

Commit `1b3a5a7` started the CI → publish → deploy path on a push to `main`, but its GKE job failed before applying resources because `gke-gcloud-auth-plugin` found no active CLI account. Commit [`f433e9a`](https://github.com/JussanN/ac215_LandmarkersAI/commit/f433e9a/checks) activated the GitHub OIDC credential in the toolchain. The project owner reported that **Deploy app succeeded** for this commit. The linked checks page is the deployment run evidence; the result was not independently queried from this environment.

## Step 3: CI and coverage

The release workflow now requires both reusable App CI and Model CI to succeed before it publishes images. App CI runs Property Resolver, RAG, Orchestrator, and Research Desk tests in their production images and retains the existing pull request API integration suites. Model CI runs the model serving suite in its image plus the ingestion, preparation, and modeling unit suites. The former `services/ui` placeholder image is retired and excluded from the active serving image claim; the Research Desk is the public UI.

The five production-image unit and API integration suites passed locally in Linux containers. Line coverage reports (executable statements and missed lines) are:

| Scope | Statements | Missed | Coverage | Suite result |
| --- | ---: | ---: | ---: | --- |
| [Property Resolver](property-resolver-coverage.json) | 160 | 32 | 80.00% | 21 passed |
| [Orchestrator](orchestrator-coverage.json) | 213 | 62 | 70.89% | 12 passed |
| [Research Desk](research-desk-coverage.json) | 824 | 71 | 91.38% | 56 passed, 43 subtests |
| [Model serving](model-serving-coverage.json) | 138 | 3 | 97.83% | 47 passed |
| [RAG](rag-coverage.json) | 247 | 30 | 87.85% | 86 passed, 22 subtests |

The [earlier host-only RAG diagnostic](rag-coverage-local-incomplete.json) is **not** a passing coverage measurement. Its local environment lacked the pinned `pypdf`/Chroma dependencies and could not sync ONNX Runtime on this Intel macOS host. The Linux RAG image supplied the passing result above.

Largest remaining missed areas are Orchestrator `execute_pipeline` (17 missed lines), `classifier_inputs` (10), and `resolve_property` (8); Property Resolver `resolve` (8), GeoSearch `_property` (8), and `_parse_search` (7); Research Desk `apply_fallback` (20) and `_snippet` (11); RAG `retrieve_context` (9) and HTTP response error paths in `do_GET`/`do_POST`; model serving has three missed lines (including `do_POST` line 88). The JSON reports contain the exact missed line numbers. RAG `src/agent.py` is an older standalone example outside the serving scope; `services/ui` is a retired placeholder frontend.

The ingestion and preparation unit suites passed locally with 2 and 9 tests. All 33 modeling unit tests also passed in the model image after mounting their shared `data/` and `artifacts/` inputs. The feature branch is [`feature/finish-ci-coverage`](https://github.com/JussanN/ac215_LandmarkersAI/tree/feature/finish-ci-coverage).

The first [GitHub Actions run](https://github.com/JussanN/ac215_LandmarkersAI/actions/runs/48426811783) failed: App CI's lint job found missing final newlines in coverage JSON and Black formatting changes in the Orchestrator API tests; Model CI's modeling test step could not import `data`. The corrected files pass `pre-commit run --all-files` locally, and the full modeling suite passes in its image with the shared `data/` and `artifacts/` mounts.

[PR #22](https://github.com/JussanN/ac215_LandmarkersAI/pull/22) merged the corrections into `main` at commit `1e15c43` (confirmed from the Git remote). The project owner reports that the PR's GitHub Actions tests passed, covering the App CI unit and API integration suites and Model CI. The table above records the measured coverage of the same production-image scopes; each exceeds the 70% gate. This environment cannot read the private Actions logs, so the PR's exact run URL and CI-reported percentages remain unverified here.

## Step 4: ML retraining automation

The new `ml-automation.yaml` workflow is prepared for ML/data code pushes to
`main`, daily runs for newly published data, and manual dispatch. It submits
the preparation → processing → training/evaluation Vertex pipeline with
run-specific GCS paths. The run record, dataset manifest, training metadata,
metrics, schema, and pass/fail gate are retained in the Actions artifact named
`milestone5-ml-<run>-<attempt>`. The gate requires validation PR-AUC ≥ 0.30,
development-test PR-AUC ≥ 0.30, and development-test commission recall ≥ 0.55;
the 2025 period is a development test rather than an untouched holdout.

The workflow now includes automated model promotion after a passing gate:
zero-traffic staging on the reviewed Vertex endpoint, a traffic switch,
`/predict` verification, rollback on failed verification or pin publication,
an updated production pin commit, and a dispatch of the existing **Deploy app**
workflow. Local gate, pipeline-record, staged-deployment, traffic-switch,
deployment-preflight, and release-pin tests pass (87 affected/modeling tests
locally). On 2026-12-09, the OIDC bootstrap extended the existing provider to
the ML workflow and created `landmarkers-github-ml@apcomp-215-508000.iam.gserviceaccount.com`
with its required bindings. No GitHub retraining run, newly trained metrics,
Vertex endpoint change, or production model pin has been observed for this
step yet. Confirm the printed `GCP_ML_AUTOMATION_SERVICE_ACCOUNT` repository
variable, merge the workflow to `main`, and capture the first real run's two
Actions evidence artifacts and resulting **Deploy app** run before claiming
live automatic deployment.

## Step 5: Active frontend and data-science pipeline coverage

The active Research Desk JavaScript is measured with Node, jsdom, and c8. Three offline tests cover proposal submission, result and precedent rendering, chat, and API failures. The [frontend report](frontend-coverage.json) measures **932 covered / 179 missed lines (83.88%)** across `common.js`, `main.js`, `chat.js`, and `precedents.js`. The 70% line gate passes locally. The two uncovered frontend functions are in `main.js`; remaining branches include popup/drawer handling, expired chat continuation, and session-cookie retry.

The Python report uses `pytest-cov` with test files and package initializers omitted. The [raw file and function report](pipeline-coverage-raw.json) and [independent-scope gate summary](pipeline-coverage.json) record **65 passing tests** and these line counts:

| Active Python scope | Covered | Missed | Coverage | 70% gate |
| --- | ---: | ---: | ---: | --- |
| `data/ingestion/` | 117 | 20 | 85.40% | Pass |
| `data/preparation/` | 333 | 71 | 82.43% | Pass |
| `modeling/` | 1,001 | 313 | 76.18% | Pass |
| `ml-workflow/` | 205 | 67 | 75.37% | Pass |

Largest remaining Python gaps are the rules-PDF download success path, dataset-builder CLI paths, full feature-selection orchestration, packaged trainer cloud I/O, and the Vertex pipeline CLI. The summary JSON lists the largest missed functions in each scope. These tests use small local fixtures and mocked cloud boundaries; they do not assert production model quality or replace the separate Step 4 promotion gate.

Scope exclusions: the retired `services/ui/` frontend; the Research Desk's browser-only `door-check.js` diagnostic and `precedent-example.js` historical example; HTML/CSS, generated coverage data, dependencies, test files, and package initializers. The Python scope includes all other `.py` modules under the four named directories. App CI now gates the frontend, and Model CI gates all four Python scopes separately. The reports above are **local measurements**; a passing GitHub Actions run link is still pending for this branch and must be added before claiming CI-verified Step 5 coverage.

## Vertex endpoint recovery

On 2026-12-10, the Deploy app HTTPS verification reached the public analysis route,
but the orchestrator logged a 404 for the reviewed Vertex endpoint
`5100498651566833664`. A direct Vertex lookup confirmed that endpoint was gone.
The registered model version 1, its GCS bundle, serving image, and reviewed
feature schema remained available; the model schema SHA-256 still matched the
production lock.

The existing model version was redeployed to endpoint `4739999575144660992`
as deployed model `5716988224191070208`, with one available replica and 100%
traffic. The [prediction check](vertex-recovery-20261210.json) passed, and a
synthetic prediction from the running GKE orchestrator pod also succeeded using
its workload identity. The reviewed lock and checksum were updated locally.
The public app still needs a release from the updated `main` pin before its
production verification can pass.
