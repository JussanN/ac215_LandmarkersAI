# Automated Tests

This directory contains unit, integration, and system tests for the
LandmarkersAI backend services: Property Resolver, Orchestrator,
and RAG Service.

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
  minimum coverage requirements.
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

## Running Tests

Each backend service maintains its own `uv` environment and dependencies.

The following commands execute the corresponding service's centralized
test suite, including unit, integration, and system tests.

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

### Application tests

The cross-service API contracts and Compose wiring tests use the
Orchestrator's locked environment and the RAG service's source code.
Docker Compose must be installed for the wiring test.

```bash
PYTHONPATH="$PWD:$PWD/services/rag_service" \
  uv run --project services/orchestrator --locked python -m unittest discover \
    -s tests/application -p 'test_*.py' -v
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

Code coverage is measured using `pytest-cov`. A minimum coverage
threshold of 50% is enforced for each backend service's configured
application code scope through the combined unit and integration tests.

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
  --cov=services.property_resolver \
  --cov-report=term-missing \
  --cov-fail-under=50
```

### Orchestrator

```bash
uv run --project services/orchestrator pytest \
  tests/orchestrator/unit/ tests/orchestrator/integration/ \
  -v --tb=short \
  --cov=services.orchestrator \
  --cov-report=term-missing \
  --cov-fail-under=50
```

### RAG Service

```bash
uv run --project services/rag_service pytest \
  tests/rag_service/unit/ tests/rag_service/integration/ \
  -v --tb=short \
  --cov=src.app \
  --cov=src.agent \
  --cov=src.vector_db \
  --cov=src.config \
  --cov-report=term-missing \
  --cov-fail-under=50
```

The RAG coverage configuration targets the selected application
modules used by the centralized test suite.

To inspect coverage across the entire RAG source package, including
modules outside the current CI coverage scope:

```bash
uv run --project services/rag_service pytest \
  tests/rag_service/unit/ tests/rag_service/integration/ \
  -v --tb=short \
  --cov=src \
  --cov-report=term-missing
```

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
- Frontend linting using ESLint.
- Unit and integration test execution for each backend service.
- Cross-service application contracts and Compose wiring tests.
- System test execution against running services.
- Application code coverage measurement and enforcement.
- Consolidated test results and coverage reporting.

### CI Execution Strategy

Docker images are built and tested within the same CI job to ensure
consistent execution environments without requiring Docker image
artifact uploads or downloads.

Unit and integration tests are executed together to measure their
combined application code coverage. System tests are executed as
separate steps to validate running service behavior.

Independent testing steps continue to execute when other test suites
fail, provided their required dependencies are available. This allows
contributors to identify multiple issues within a single CI run.

Mandatory test failures, linting failures, and insufficient code
coverage cause the CI pipeline to fail.

### CI Test Results

The GitHub Actions Summary page provides a consolidated report containing:

- Docker build status.
- Unit and integration test results for each backend service.
- Application test results.
- System test results for each backend service.
- Application code coverage percentages for each backend service.
- Coverage threshold compliance.
- Overall CI pipeline status.

Detailed test results, error messages, and uncovered line numbers
are available within the individual GitHub Actions execution logs.

A minimum coverage threshold of 50% is enforced for each backend
service's configured application code scope.

Contributors should run their respective service tests locally before
pushing changes to GitHub to identify issues early and avoid
unnecessary CI failures.

The Docker image builds, unit tests, integration tests, and system
tests are consolidated into a single **Build and Test** job to avoid
intermediate Docker image artifact storage and associated GitHub
Actions storage quota limitations. To view the detailed test
results, navigate to the **Actions** tab, select a CI Pipeline
workflow run, and click on the **Build and Test** job. Expand the
individual steps to inspect the unit, integration, and system test
results for the Property Resolver, RAG Service, and Orchestrator,
including individual test cases, execution logs, and code coverage
reports. Additional tests can be inspected under the
**Model Deployment Tests** and **Application Tests** jobs. The
workflow run's **Summary** page also provides consolidated tables
of test outcomes, code coverage percentages, and whether each
service meets the minimum 50% coverage requirement.
