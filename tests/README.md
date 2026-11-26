# Automated Tests

This directory contains unit, integration, and system tests for the
LandmarkersAI backend services: Property Resolver, Orchestrator,
and RAG Service.

## Running Tests

Each backend service maintains its own `uv` environment and dependencies.
The following commands execute the full test suite, including unit,
integration, and system tests.

Run all commands from the repository root.

### Property Resolver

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

## Test Types

- **Unit tests:** Verify individual functions, input validation,
  business logic, and error handling.
- **Integration tests:** Verify interactions between components,
  API endpoints, and dependencies.
- **System tests:** Verify service behavior through live HTTP requests
  and running service processes.

To run a specific test type, append `/unit/`, `/integration/`, or
`/system/` to the corresponding service test directory.

System tests that depend on a running service require the service
to be started before execution.

## Continuous Integration

GitHub Actions automates builds, linting, test execution, and code
coverage reporting, with a minimum backend and API code coverage
requirement of 50%.

Contributors should run their respective service tests locally before
pushing changes to GitHub to identify issues early and avoid
unnecessary CI failures.