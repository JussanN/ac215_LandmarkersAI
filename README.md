# LandmarkersAI Research Desk

LandmarkersAI helps a reviewer explore a proposed change to a New York City landmark. Enter an address and a description of the work. The app resolves the property, estimates the likelihood of Commission review, and retrieves NYC Landmarks Preservation Commission (LPC) rules and historical permits. The reviewer can inspect the sources and ask follow-up questions. The probability estimates a review pathway. An LPC decision requires human review.

## Run locally

Use Bash on Linux or WSL2, Python 3.12, Git, and uv. Docker Engine or Docker Desktop with WSL integration and Compose v2 are needed for the container tests. The live deployment additionally needs a billing-enabled GCP project, the team's prepared datasets and RAG snapshot, access to the configured Gemini models, and the Google Cloud, GitHub, and Kubernetes CLIs.

For a first look, run the recorded 17 King Street example and open **http://127.0.0.1:18100**. Use the prefilled address and work description. Ctrl+C stops the Desk.

```bash
bash scripts/m4-research-desk.sh demo
```

For a credential-free integration test, run the following from the repository root with Docker running. It sends requests across all five HTTP services, uses the existing trained classifier, and checks session isolation and source citations. CI runs the same test on pull requests.

```bash
python3 -m unittest scripts.ms5_ml.test_gate
bash scripts/ms5_integration/run.sh
```

## Deploy Milestone 5

| Step | Follow this guide | What to keep |
|---|---|---|
| 1. Run unit tests in each image and measure backend coverage | [GitHub Actions and local commands](docs/MS5_CI.md) · [coverage and missed functions](docs/MS5_COVERAGE.md) | PR checks, line report, missed functions |
| 2. Prepare the Google Cloud project and GitHub identity | [GKE setup](docs/MS5_GKE.md) | Cluster, namespace, registry, and repository variables |
| 3. Merge the tested change into `main` | [Training and release criteria](docs/MS5_MODEL.md) | Actions run URL, exact data generations, model version and measured metrics |
| 4. Verify the public release | [Public acceptance test](docs/MS5_ACCEPTANCE.md) · [RAG index check](docs/MS5_RAG.md) | Successful public request, live model version, and traceable rule and permit IDs |
| 5. Scale the resolver up and down | [GKE scaling commands](docs/MS5_GKE.md) | Timestamped before, scale-up and scale-down log |
| 6. Prepare the booth and submit | [Showcase and submission](docs/MS5_SHOWCASE.md) · [Medium draft](docs/MS5_MEDIUM_DRAFT.md) | Public URL, QR, 6-minute MP4, Medium link and individual forms |

The `MS5 test and release` workflow tests seven container environments. A merge to `main` starts the release pipeline. A daily check and a data-ready event also detect changes to the prepared source objects. Training builds chronological splits, fits and calibrates the model, and checks the saved classifier on later-dated records. A passing model and passing tests are required before the workflow updates GKE. The live acceptance step checks the served model version and sends a real request through the public app.

## How the live application works

```mermaid
flowchart TD
    user["Visitor"] --> desk["Research Desk"]
    desk --> orchestrator["Orchestrator"]
    orchestrator --> resolver["NYC property resolver"]
    orchestrator --> classifier["Private CatBoost classifier"]
    orchestrator --> rag["RAG service"]
    rag --> index["Pinned Chroma index"]
    rag --> gemini["Gemini"]
    desk --> gemini
```

Research Desk is the public entry point. The four backend services use cluster-internal addresses. The classifier loads an approved bundle from GCS and serves the pathway prediction in GKE. The RAG pod restores the team's Chroma snapshot and retrieves both rules and permits. The Desk's Quick Answer and Research Council reuse the evidence attached to the visitor's saved analysis.

After a successful release, use the same terminal with credentials for the team cluster.

```bash
kubectl -n landmarkers-ms5 get deployments,services
PUBLIC_URL=$(bash deploy/ms5/public-url.sh)
printf '%s\n' "$PUBLIC_URL"
bash deploy/ms5/scale-evidence.sh
```

Open the printed URL. Try **17 King Street, New York, NY** and **Replace the existing wood windows with double-hung aluminum windows.** Review the pathway, source records, and report. Ask Quick Answer to quote a rule from this proposal. See the [acceptance guide](docs/MS5_ACCEPTANCE.md) for the API equivalent and [showcase guide](docs/MS5_SHOWCASE.md) to generate the QR code once the live check passes.

## Limits that affect the demo

- Research Desk stores a browser's session, saved analyses, and chat history in one process. It runs as one pod with one worker. A restart invalidates prior sessions. The scaling demonstration uses the stateless property resolver.
- The MS4 classifier's historical splits use 2019–2023 for training, 2024 for validation, and 2025 for evaluation. Subsequent records outside the configured windows require a deliberate split update. Use the new release report when discussing model performance.
- The RAG index and classifier are versioned separately. Retraining the classifier does not re-index new permits. The MS4 restore receipt pins a 21,127-record snapshot. The final run must still have read access to those GCS object generations and to the release's pinned building lookup.
- The booth uses a public HTTP load balancer by default. Use public example proposals. The app depends on NYC GeoSearch, GCS, model availability and quota. A failed component can return partial results. The public release check rejects degraded results.
- The local MS4 live Compose launcher still targets the older Vertex endpoint and requires a verified schema and local credentials. The GKE release uses its private classifier endpoint. The existing MS4 local workflow is described in [Research Desk](services/research_desk/README.md).

[Course requirements and submission deadline](https://harvard-iacs.github.io/2026-AC215/milestone5/)
