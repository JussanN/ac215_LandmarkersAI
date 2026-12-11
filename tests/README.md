# Automated Tests

This directory contains unit, integration, and system tests for the
LandmarkersAI backend services: Property Resolver, Orchestrator,
RAG Service, and Model Deployment.

## Testing Strategy

The testing strategy follows a layered approach to validate individual
components, interactions between components, and running application services.

- **Unit tests:** Verify individual functions, input validation,
  business logic, and error handling. External dependencies are mocked
  where appropriate to ensure isolated and reproducible tests.
- **Integration tests:** Verify interactions between components,
  API endpoints, request and response handling, and dependencies.
- **System tests:** Verify service behavior through live HTTP requests
  and running service processes, including health checks, invalid requests,
  and failure handling.

External dependencies, such as the NYC GeoSearch API and Vertex AI
endpoints, are mocked where appropriate to reduce reliance on external
services and cloud credentials during automated testing.

## Testing Tools

- **Pytest:** Framework for discovering and executing automated tests.
- **pytest-cov:** Measures application code coverage and enforces
  minimum coverage requirements for the backend services and Model Deployment.
- **unittest:** Runs the host-side model container system test.
- **unittest.mock:** Mocks external dependencies and isolates
  application components.
- **FastAPI TestClient:** Tests API endpoints without requiring
  a running HTTP server.
- **Requests:** Sends HTTP requests to running services during
  system testing.
- **Docker:** Provides isolated and consistent environments for
  service execution and testing in CI.
- **GitHub Actions:** Automates builds, linting, test execution,
  and coverage reporting.
- **uv:** Manages service-specific Python environments and dependencies.


## Implemented Tests

### Property Resolver

Tests validate the property address resolution service, including:

- Address normalization and parsing.
- Request schema and input validation.
- Successful property resolution and property-not-found scenarios.
- External NYC GeoSearch API interactions.
- Timeout and error handling.
- API endpoint behavior.
- Live HTTP service availability and health checks.

### Orchestrator

Tests validate the orchestration of backend services and model
predictions, including:

- Input validation and request processing.
- Rejection of invalid or incomplete requests.
- Interactions with backend services.
- Mocked Vertex AI model predictions.
- API endpoint behavior and response handling.
- Live HTTP requests and service availability.
- Handling of invalid endpoints and unsupported HTTP methods.

### RAG Service

Tests validate retrieval-related components and service behavior,
including:

- Vector database operations.
- Retrieval-related application logic.
- ChromaDB initialization and index availability.
- Service readiness and health checks.
- Index manifest and document count consistency.
- Retrieval failure handling when the index is unavailable or inconsistent.
- Service recovery following restoration of a valid index manifest.

The RAG system test uses a disposable ChromaDB index and launches
its own service subprocess to validate runtime behavior without
requiring the production index.

### Model Deployment

Unit tests cover prediction handling and deployment failures. Integration
tests cover HTTP prediction with a generated model bundle, offline GCS
download and startup, and the deployment launcher's command handoff. The
local system test starts the built image with its normal Docker command,
mounts the tracked prototype bundle read-only, and checks `/health` and
`/predict`. A separate post-deployment check sends a request to an already
deployed Vertex endpoint and records the deployed model, image, and artifact.
It is run after deployment, outside pull request CI.

## Running Tests Locally (for developers)

### Prerequisites

- Python 3.12.
- `uv` package manager.
- Access to the LandmarkersAI repository.

Run all commands from the repository root.

### Property Resolver

First, start the Property Resolver service on port 8080:

```bash
uv run --project services/property_resolver uvicorn services.property_resolver.app:app --app-dir . --port 8080
```

Keep the service running and execute the tests in a separate terminal:

```bash
uv run --project services/property_resolver pytest tests/property_resolver/ -v
```

### Orchestrator

First, start the Orchestrator service on port 8002:

```bash
uv run --project services/orchestrator uvicorn services.orchestrator.app:app --app-dir . --port 8002
```

Keep the service running and execute the tests in a separate terminal:

```bash
uv run --project services/orchestrator pytest tests/orchestrator/ -v
```

### RAG Service

```bash
uv run --project services/rag_service pytest tests/rag_service/ -v
```

The RAG system test initializes a disposable ChromaDB index and starts
its own service subprocess. No manual server startup is required.

### Model Deployment

Docker is required for the container system test. From the repository root,
build the same image used by CI:

```bash
docker build -f model-deploy/Dockerfile -t landmarkers-model-deploy:local .
```

Run the unit and integration suite in that image, as CI does:

```bash
docker run --rm \
  -v "$PWD/tests/model-deploy:/app/tests/model-deploy:ro" \
  -v "$PWD/model-deploy/deploy_model.py:/app/model-deploy/deploy_model.py:ro" \
  -v "$PWD/model-deploy/run_deploy.sh:/app/model-deploy/run_deploy.sh:ro" \
  -v "$PWD/scripts:/app/scripts:ro" \
  landmarkers-model-deploy:local \
  uv run --project modeling --locked python -m pytest \
    tests/model-deploy/unit tests/model-deploy/integration -q \
    --cov=model-deploy \
    --cov-report=term-missing \
    --cov-fail-under=70
```

Run the system test on the host so it can start the image with its normal
Dockerfile command:

```bash
MODEL_DEPLOY_IMAGE=landmarkers-model-deploy:local \
  python3 -m unittest discover -s tests/model-deploy/system -p 'test_*.py' -v
```

After deploying to Vertex, authenticate `gcloud` and pass the existing
project, region, and endpoint ID to the read-only post-deployment check:

```bash
python3 scripts/check_model_endpoint.py \
  --project YOUR_PROJECT \
  --region YOUR_REGION \
  --endpoint-id YOUR_ENDPOINT_ID \
  --output endpoint-check.json
```

The check exits nonzero if the deployed model or prediction fails validation.
See `model-deploy/README.md` for deployment and cleanup instructions.

### Application tests

The cross-service API contracts and Compose wiring tests use the
Orchestrator's locked environment and the RAG service's source code.
Docker Compose must be installed for the wiring test.

```bash
PYTHONPATH="$PWD:$PWD/services/rag_service" \
  uv run --project services/orchestrator --locked python -m unittest discover \
    -s tests/application -p 'test_*.py' -v
```

### Deployment tests

Run the offline release, GKE, and model promotion checks with pytest in the locked modeling environment:

```bash
uv run --project modeling --locked python -m pytest tests/deployment -q
```

### Running Specific Test Types

To run a specific test type, append `/unit/`, `/integration/`, or
`/system/` to the corresponding service test directory.

For example, to run only the Orchestrator unit tests:

```bash
uv run --project services/orchestrator pytest tests/orchestrator/unit/ -v
```

To run only the Orchestrator integration tests:

```bash
uv run --project services/orchestrator pytest tests/orchestrator/integration/ -v
```

To run only the Orchestrator system tests:

```bash
uv run --project services/orchestrator pytest tests/orchestrator/system/ -v
```

To run both unit and integration tests:

```bash
uv run --project services/orchestrator pytest tests/orchestrator/unit/ tests/orchestrator/integration/ -v
```

Unit and integration tests do not require manually running services.

Property Resolver and Orchestrator system tests require their respective
services to be running before execution. The RAG system test manages
its own service process.

## Code Coverage

Code coverage is measured using `pytest-cov`. A minimum coverage threshold
of 70% is enforced for Property Resolver, Orchestrator, RAG Service,
Research Desk, and Model Deployment over their configured application code scopes through the
combined unit and integration tests. Model Deployment measures the Python
modules in `model-deploy/` (`model_server.py` and `deploy_model.py`). Its
shell launcher and post-deployment checker are tested but are outside that
coverage scope.

Coverage reports identify:

- Total executable statements.
- Missing statements.
- Application code coverage percentages.
- Uncovered line numbers.

The following commands reproduce the coverage configuration used
in the CI pipeline.

### Property Resolver

```bash
uv run --project services/property_resolver pytest \
  tests/property_resolver/unit/ tests/property_resolver/integration/ \
  -v --tb=short \
  --cov=services.property_resolver.app \
  --cov=services.property_resolver.config \
  --cov=services.property_resolver.geosearch \
  --cov=services.property_resolver.schemas \
  --cov-report=term-missing \
  --cov-fail-under=70
```

### Orchestrator

```bash
uv run --project services/orchestrator pytest \
  tests/orchestrator/unit/ tests/orchestrator/integration/ \
  -v --tb=short \
  --cov=services.orchestrator.app \
  --cov-report=term-missing \
  --cov-fail-under=70
```

### RAG Service

```bash
uv run --project services/rag_service pytest \
  tests/rag_service/unit/ tests/rag_service/integration/ \
  -v --tb=short \
  --cov=src.app \
  --cov=src.vector_db \
  --cov=src.config \
  --cov-report=term-missing \
  --cov-fail-under=70
```

The RAG coverage configuration targets the selected application
modules used by the centralized test suite. The old standalone
`src/agent.py` example was removed during final cleanup.

### Research Desk

```bash
uv run --project services/research_desk --locked --extra live \
  --with pytest --with pytest-cov python -m pytest services/research_desk/tests -q \
  --cov=services.research_desk --cov-report=term-missing --cov-fail-under=70
```

To inspect coverage across the entire RAG source package, including
modules outside the current CI coverage scope:

```bash
uv run --project services/rag_service pytest \
  tests/rag_service/unit/ tests/rag_service/integration/ \
  -v --tb=short \
  --cov=src \
  --cov-report=term-missing
```

### Model Deployment

Use the Docker command in **Running Tests Locally → Model Deployment** to
reproduce CI's model-deployment coverage gate. It measures the Python files
in `model-deploy/` and fails below 70%.

System tests are executed separately because they interact with running
application processes. Coverage generated by these separate processes
is not included in the current unit and integration coverage reports.

## Continuous Integration

GitHub Actions automates builds, linting, test execution, and code
coverage reporting.

The CI workflow is defined in `.github/workflows/ci.yaml` and includes
the following checks:

- Docker image builds for all backend services.
- Python linting and formatting checks using pre-commit.
- Active Research Desk frontend linting using ESLint, plus its JavaScript flow tests and c8 line-coverage gate.
- Unit and integration test execution for each backend service.
- Cross-service application contracts and Compose wiring tests.
- System test execution against running services.
- Application code coverage measurement and enforcement for Property
  Resolver, Orchestrator, RAG Service, Research Desk, and Model Deployment.
- Ingestion and preparation unit tests, independent ingestion/preparation/modeling/ML workflow coverage gates, and modeling unit tests in Model CI.
- Consolidated test results and coverage reporting.

### CI Execution Strategy

Docker images are built and tested within the same CI job to ensure
consistent execution environments without requiring Docker image
artifact uploads or downloads.

Unit and integration tests are executed together for each service.
All five serving suites measure combined application code coverage. System tests
run as separate steps to validate running service behavior.

Independent testing steps continue to execute when other test suites
fail, provided their required dependencies are available. This allows
contributors to identify multiple issues within a single CI run.

Mandatory test failures, linting failures, and insufficient code
coverage cause the CI pipeline to fail.

### CI Test Results

The GitHub Actions **Summary** page has separate App CI and Model CI reports.
App CI displays cross-service contracts, the four app images, backend and
system tests, Research Desk backend and frontend tests, coverage, release
inputs, and linting. Model CI displays data and training tests, the four
independent pipeline coverage gates, and model image and system tests. A
minimum 70% line-coverage gate applies to each measured scope. Both workflows
must pass before the app release publishes images. A passing CI run verifies
local image behavior; only a post-deployment check verifies a particular
Vertex deployment.

In **Actions**, open **CI Pipeline → Test Summary** for App CI and **Model CI →
Model CI Summary** for the pipeline and model. Detailed logs are in **App
Images and Backend Tests**, **Research Desk Tests**, **Application Tests**,
and **Model Image and Tests**. The frontend and pipeline coverage JSON reports
are retained as run artifacts. The four app images are built and tested in
one job, avoiding intermediate image artifact storage.
