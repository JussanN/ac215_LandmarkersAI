# Automated Tests

This directory contains unit and integration tests for the LandmarkersAI
backend services: Property Resolver, Orchestrator, and RAG Service.

The tests verify individual components, API behavior, service interactions,
and error handling. External dependencies are mocked where appropriate
to ensure consistent and reproducible results.

## Running Tests

From the repository root, run all tests:

```bash
uv run pytest tests/ -v
```

Run unit tests:

```bash
uv run pytest tests/unit/ -v
```

Run integration tests:

```bash
uv run pytest tests/integration/ -v
```

Run tests with code coverage:

```bash
uv run pytest tests/ --cov=services --cov-report=term-missing
```

## Property Resolver

Tests verify address validation, street address normalization, address
parsing, GeoSearch response processing, and API error handling.

Integration tests exercise the FastAPI endpoints, including
`GET /health` and `POST /resolve`.

External NYC GeoSearch API requests are mocked to test successful
address resolution, unmatched properties, provider errors, and timeouts
without relying on network availability.

## Orchestrator

Tests verify request validation, pipeline execution, prediction
processing, and communication between backend services.

External requests to the Property Resolver, RAG Service, and Vertex AI
endpoint, as well as authentication token generation, are mocked where
appropriate to isolate the orchestration logic.

## RAG Service

Tests exercise the RAG service against a temporary, persisted ChromaDB
index containing sample rule and permit documents.

A local RAG process is started on a dynamically assigned port.
`GET /health` verifies index readiness and consistency between the
persisted document count and the index manifest.

When the document count does not match the manifest, `GET /health`
returns HTTP 503 with `RAG_INDEX_UNAVAILABLE`, and `POST /retrieve`
returns HTTP 503 with `RAG_RETRIEVAL_FAILED`.

Restoring the correct manifest count returns the service to a healthy
state without restarting the process.

The temporary database and service subprocess are automatically cleaned
up after execution.

## Continuous Integration

GitHub Actions automates builds, linting, test execution, and code
coverage reporting.

The minimum backend and API code coverage target is 50%.

Contributors should run the relevant tests locally before pushing
changes to the repository.

Mocked tests and disposable index tests do not require production
ChromaDB data, GCP credentials, or deployed cloud services.