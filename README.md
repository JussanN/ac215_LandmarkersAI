# LandmarkersAI

[LandmarkersAI](https://landmarkersai.com/) helps people explore whether proposed work on a New York City landmark is likely to receive staff or Commission review. It combines an address lookup, a pathway prediction, retrieved permit and rules evidence, a preliminary report, and follow-up research chat. Results are research aids, not LPC decisions.

## How it works

```text
Browser → Research Desk → Orchestrator → Property Resolver → NYC GeoSearch
                                    ├→ Vertex AI pathway model
                                    └→ RAG service → Chroma snapshot + Gemini
```

The public Gateway serves only `services/research_desk`. Its Python backend owns the browser session and calls `services/orchestrator`; the orchestrator coordinates `services/property_resolver`, the reviewed Vertex model, and `services/rag_service`. The four app services run as separate containers. `data/ingestion` and `data/preparation` prepare LPC data; `modeling` and `ml-workflow` build and evaluate the classifier. `model-deploy` serves it on Vertex. The historical example page and browser diagnostic remain in Research Desk because the UI and walkthrough still link to them.

## Prerequisites and local setup

- Python 3.12 and [`uv`](https://docs.astral.sh/uv/); Node.js 20 and npm for frontend checks.
- Docker with Compose v2 for the four-service local stack, or only Python/uv for the saved Research Desk demo.
- Google Cloud CLI and readable Application Default Credentials for the live stack. The account needs the project's Vertex, Gemini, and pinned GCS resources. Live requests can incur cloud charges.

Run commands from the repository root. For an offline walkthrough using the bundled 17 King Street result:

```bash
bash scripts/m4-research-desk.sh demo
# Open http://127.0.0.1:18100/
```

The demo accepts the saved address and work description shown on the form. For the live four-service stack:

```bash
gcloud auth application-default login
bash scripts/m4-compose.sh up -d
bash scripts/m4-compose.sh check
# Open http://127.0.0.1:18100/
bash scripts/m4-compose.sh down
```

The launcher checks the classifier schema, builds the images, and waits for the services. `check` probes health and retrieval without sending a live proposal. See [Research Desk setup](services/research_desk/README.md) for credentials and troubleshooting.

## Use the UI and API

In the UI, enter a NYC address and describe the work, then submit the proposal. The result shows the predicted review pathway, evidence, permit comparisons, and a report. Open the linked chat to ask a follow-up question about that saved result. A result belongs to one browser session and expires when its Research Desk process restarts.

The same-origin API is also available to local clients. In demo mode, this example uses the exact bundled proposal. The cookie jar keeps the analysis and follow-up request in the same session:

```bash
curl -sS -c /tmp/landmarkers-cookies -b /tmp/landmarkers-cookies \
  http://127.0.0.1:18100/api/config
curl -sS -c /tmp/landmarkers-cookies -b /tmp/landmarkers-cookies \
  -H 'Content-Type: application/json' \
  -d '{"address":"17 King Street, New York, NY","proposed_work":"Replace existing wood windows with double-hung aluminum windows"}' \
  http://127.0.0.1:18100/api/analyze
```

The analysis response contains `analysis_id`. Use `GET /api/results/{analysis_id}` or `POST /api/chat` with that ID and a question. The [Research Desk API implementation](services/research_desk/app.py) defines the request fields and validation.

## Tests and coverage

App CI tests cross-service contracts and Compose wiring; builds the four app images; runs Research Desk backend and frontend tests; and runs Property Resolver, RAG, and Orchestrator unit, integration, and system tests. Model CI tests ingestion, preparation, modeling, ML workflow, and the model deployment image. Both workflows gate a release. Each measured service, the active frontend, and each of the four Python pipeline scopes must reach **70% line coverage**. The GitHub Actions summaries show run-specific results. Vertex `/predict` verification runs after deployment rather than in pull request CI.

Useful local commands:

```bash
uv run --project services/research_desk --locked --extra live \
  --with pytest --with pytest-cov python -m pytest services/research_desk/tests -q \
  --cov=services.research_desk --cov-report=term-missing --cov-fail-under=70
npm ci --prefix services/research_desk
npm run test:ui --prefix services/research_desk
npx --yes eslint@8 services/research_desk/ui/{common,main,chat,precedents}.js \
  --config services/research_desk/.eslintrc.json
uv run --project modeling --locked python -m pytest -q \
  data/ingestion/tests data/preparation/tests modeling/tests ml-workflow/tests tests/coverage \
  --cov=data/ingestion --cov=data/preparation --cov=modeling --cov=ml-workflow \
  --cov-config=.coveragerc.pipeline \
  --cov-report=json:docs/evidence/milestone5/pipeline-coverage-raw.json
python scripts/check_pipeline_coverage.py \
  --coverage docs/evidence/milestone5/pipeline-coverage-raw.json \
  --output docs/evidence/milestone5/pipeline-coverage.json
uv run --project modeling --locked python -m pytest tests/deployment -q
```

The active frontend coverage scope is `services/research_desk/ui/{common,main,chat,precedents}.js`. The diagnostic `door-check.js`, historical `precedent-example.js`, HTML/CSS, generated files, and dependencies are outside that line gate. The Python pipeline gate excludes tests, package initializers, generated files, and dependencies; it reports ingestion, preparation, modeling, and ML workflow separately. See [test instructions](tests/README.md) for more commands and scope details. Check the GitHub Actions run for its test and coverage results.

## Deployment and recovery

Every push to `main` runs **Deploy app**: App CI and Model CI must pass before images are published and the reviewed release bundle is deployed to GKE. The public URL is [landmarkersai.com](https://landmarkersai.com/). A manual **Deploy app** run from `main` can publish without deployment by turning off `deploy_to_production`. **ML retraining and evaluation** has no daily schedule. On an ML/data code push to `main` or a manual dispatch from `main`, it first compares the NYC LPC permit and building row-update timestamps with the last processed versions in GCS. It skips App CI, Model CI, and Vertex when neither source changed; a missing marker establishes a baseline without training. A failed data check stops the workflow before training. When data changed, the workflow runs the tests and Vertex pipeline, then gates new metrics before model promotion. See [deployment](deployment/README.md) and [model promotion](model-deploy/README.md) for the full procedures.

For an already public GKE site, the reviewed manual update and verification commands are:

```bash
bash deployment/scripts/push-gke-images.sh
bash deployment/scripts/deploy-gke.sh
uv run --project deployment --locked python deployment/scripts/verify-gke.py https://landmarkersai.com/
```

Restore a previous release by checking out its source commit, selecting its saved release bundle, and following the [release-bundle recovery procedure](deployment/README.md#release-bundles-and-recovery). A single-service `kubectl rollout undo` does not restore the matching schema or other image pins. The automated model-promotion workflow records the prior Vertex traffic split and rolls back a failed candidate check; see its [promotion recovery instructions](model-deploy/README.md#gated-promotion-to-the-production-endpoint).

## Milestone 5 evidence

The [Milestone 5 evidence directory](docs/evidence/milestone5/) contains the [GKE scale-up and scale-down log](docs/evidence/milestone5/gke-scale-20261209T024303Z.txt). It records the Property Resolver at **1 Ready pod → 2 Ready pods → 1 Ready pod**, including the `kubectl` commands and pod counts. The scale-up script stopped before its planned scale-down because the local release bundle had a different Git SHA; the scale-down was completed manually. Its API verification did not pass, so the log demonstrates replica scaling and restoration, not successful API behavior at both replica counts.

## Known limitations and retained history

Research Desk has no end-user login or rate limiting. It stores results and chat turns in one process, so a restart loses them. RAG restores a pinned GCS snapshot on start and has no persistent volume. Live results depend on NYC GeoSearch, Vertex AI, Gemini, and those services' permissions and availability. The GKE cluster is zonal with two fixed nodes. The 2025 evaluation period is a development test, not an untouched holdout. Check the relevant GitHub Actions run before claiming a live deployment or retraining run succeeded.

The retired `services/ui` and `services/pipeline_runner` prototypes, old resolver and RAG example code, unreferenced proposal samples, stale CI summary scripts, and generated files tracked by mistake were removed. The repository-root `src/` contained no files; the live `src` package is under `services/rag_service/`. The Research Desk `sample.json` is retained because demo mode, tests, Docker packaging, and deployment verification use it. Historical walkthrough scripts, diagrams, tracked model artifacts, release inputs, and evidence remain for the project submission.
