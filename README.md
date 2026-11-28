# LandmarkersAI

LandmarkersAI is an AC215 course project for estimating whether proposed work on a New York City landmark is likely to receive staff or Commission review.

The active prototype contains these independent components:

- `data/ingestion`: downloads complete LPC permit and building CSVs (Add in Milestone 3: Data versioning and GCS bucket).
- `data/normalization`: contains reusable identifier, designation, date, review-label, and worktype rules.
- `data/preparation`: builds shared prepared CSVs and prepares proposal inputs. The Vertex ML workflow processes those prepared files into temporal training splits and publishes a manifest-backed dataset to GCS.
- `services/property_resolver`: resolves NYC addresses with public GeoSearch.
- `modeling`: contains the separate environment for model training (Added in Milestone 3:  W&B experiment tracking).
- `ml_workflow`: contains the Vertex AI Pipeline code for data preparation, preprocessing, and model training. 
- `model-deploy`: registers the trained model, creates a Vertex AI endpoint, and tests model predictions. 
- `services/rag_service`: retrieval service with its own environment (Added in Milestone 3: ChromaDB/RAG endpoint).
- `services/orchestrator`: orchestration service that coordinates property resolution, model prediction, RAG retrieval, and final report generation. (Added in Milestone 3: Orchestration through Endpoint/API calls).
- `services/research_desk`: the primary Milestone 4 user interface and chat application.
- `tests`: centralized unit, integration, and system tests for the backend services.

- `services/ui`: The former `services/ui` folder contains the retired placeholder frontend. It is no longer the application entry point; use `services/research_desk` instead.


## Milestone 4 work

Milestone 4 turns the Milestone 3 services into a user-facing, testable application:
- connected the frontend to the orchestrator API;
- added an UI with proposal results, evidence, precedents, reports, and follow-up chat;
- added validation and user-visible error handling;
- containerized the UI and supporting services for local execution;
- added unit, integration, system, and browser-oriented tests; and
- added GitHub Actions checks for builds, linting, tests, and coverage.

The main request flow is:

```text
Address and proposed work
        -> Research Desk
        -> Orchestrator API
        -> Property resolver + Vertex AI endpoint
        -> RAG service + Gemini
        -> Preliminary report and research chat
```

### Run the Research Desk (Frontend) locally

From the repository root, run:

`gcloud auth application-default login`
`bash scripts/m4-compose.sh up -d`

Open the application at:

`http://127.0.0.1:18100/`


### Run the tests

The repository uses `pytest`, `pytest-cov`, `uv`, Docker, and GitHub Actions.
The complete local CI-style check can be started with:

`bash scripts/run_ci_local.sh`

Unit and integration tests use mocks where appropriate. System tests validate running service processes and HTTP behavior. The CI configuration enforces a minimum 50% coverage threshold for each configured backend application scope.

For more detail, see the component documentation:

- [Tests](tests/README.md)
- [Research Desk](services/research_desk/README.md)


### Evidence

See [Milestone 4 evidence](docs/milestone4_deck.pdf) for User Flow, Solution Architecture, Technical Architecture and API contracts.

