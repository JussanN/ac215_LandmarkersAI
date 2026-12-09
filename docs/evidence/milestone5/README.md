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

The first [GitHub Actions run](https://github.com/JussanN/ac215_LandmarkersAI/actions/runs/48426811783) failed: App CI's lint job found missing final newlines in coverage JSON and Black formatting changes in the Orchestrator API tests; Model CI's modeling test step could not import `data`. The corrected files pass `pre-commit run --all-files` locally, and the full modeling suite passes in its image with the shared `data/` and `artifacts/` mounts. A passing pull request run and its image, API integration, and coverage results still need to be recorded before Step 3 can be marked complete.
