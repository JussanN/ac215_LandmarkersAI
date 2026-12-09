# Milestone 5 evidence

## Kubernetes scaling

- [Completed GKE 1 → 2 → 1 demonstration](gke-scale-20261209T024303Z.txt): scale-up reached two Ready pods. The script then stopped because the local release bundle's Git SHA did not match the checkout. Manual scale-down restored one Ready pod; the commands and resulting state are recorded in the log.

The log supplies the 1 → 2 → 1 commands and Ready counts. Its API verification stopped at the release-bundle SHA check, so it does not demonstrate a successful API check at both replica counts.

## Main-merge deployment

Commit `1b3a5a7` started the CI → publish → deploy path on a push to `main`, but its GKE job failed before applying resources because `gke-gcloud-auth-plugin` found no active CLI account. Commit [`f433e9a`](https://github.com/JussanN/ac215_LandmarkersAI/commit/f433e9a/checks) activated the GitHub OIDC credential in the toolchain. The project owner reported that **Deploy app succeeded** for this commit. The linked checks page is the deployment run evidence; the result was not independently queried from this environment.

## Step 3: CI and coverage

The release workflow now requires both reusable App CI and Model CI to succeed before it publishes images. App CI runs Property Resolver, RAG, Orchestrator, and Research Desk tests in their production images and retains the existing pull request API integration suites. Model CI runs the model serving suite in its image plus the ingestion, preparation, and modeling unit suites. The former `services/ui` placeholder image is retired and excluded from the active serving image claim; the Research Desk is the public UI.

Local line coverage reports (executable statements and missed lines) are:

| Scope | Statements | Missed | Coverage | Suite result |
| --- | ---: | ---: | ---: | --- |
| [Property Resolver](property-resolver-coverage.json) | 160 | 32 | 80.00% | 21 passed |
| [Orchestrator](orchestrator-coverage.json) | 213 | 62 | 70.89% | 12 passed |
| [Research Desk](research-desk-coverage.json) | 821 | 71 | 91.35% | 56 passed |
| [Model serving](model-serving-coverage.json) | 138 | 3 | 97.83% | 47 passed |
| [RAG local diagnostic](rag-coverage-local-incomplete.json) | 247 | 68 | 72.47% | Incomplete; 65 passed and 17 failed |

The RAG diagnostic is **not** a passing coverage measurement. Its local environment lacks the pinned `pypdf`/Chroma dependencies and cannot sync the pinned ONNX Runtime on this Intel macOS host; several HTTP tests also cannot bind a loopback port in the sandbox. The Linux image CI run must establish the RAG result. The other four reports came from passing suites; model HTTP integration tests were rerun with local loopback permission.

Largest remaining missed areas are Orchestrator `execute_pipeline` (17 missed lines), `classifier_inputs` (10), and `resolve_property` (8); Property Resolver `resolve` (8), GeoSearch `_property` (8), and `_parse_search` (7); Research Desk `apply_fallback` (20) and `_snippet` (11); model serving has three missed lines (including `do_POST` line 88). The incomplete RAG diagnostic shows `do_POST` (19), `do_GET` (13), and `retrieve_context` (9). The JSON reports contain the exact missed line numbers. RAG `src/agent.py` is an older standalone example outside the serving scope; `services/ui` is a retired placeholder frontend.

The ingestion, preparation, and modeling unit suites passed locally with 2, 9, and 33 tests respectively. A pull request CI run and its image, API integration, and coverage results still need to be recorded here before Step 3 can be marked complete.
