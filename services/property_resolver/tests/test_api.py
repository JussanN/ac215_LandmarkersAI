from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from .. import geosearch
from ..app import app
from ..schemas import PropertyResolution

ADDRESS = "123 Example Street, Manhattan, NY"
SECRET_SENTINEL = "mock-secret-that-must-not-leak"


@pytest.fixture
def resolver(monkeypatch):
    """Replace GeoSearch resolution with a controllable mock."""
    resolve = Mock()
    monkeypatch.setattr(geosearch, "resolve_address", resolve)
    return resolve


@pytest.fixture
def client():
    """Provide a local HTTP test client for the resolver API."""
    with TestClient(app) as client:
        yield client


def test_health(client, resolver):
    """Check that the health endpoint does not call GeoSearch."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    resolver.assert_not_called()


def test_resolve_success_contract(client, resolver):
    """Check the successful address-resolution response shape."""
    result = PropertyResolution(
        input_address=ADDRESS,
        normalized_address="123 EXAMPLE STREET",
        borough="MANHATTAN",
        borough_code="1",
        block="123",
        lot="4",
        bbl="1001230004",
        status="resolved",
    )
    resolver.return_value = result
    response = client.post("/resolve", json={"address": ADDRESS})
    assert response.status_code == 200
    assert response.json() == result.model_dump()
    assert PropertyResolution.model_validate(response.json()) == result
    resolver.assert_called_once_with(ADDRESS)
    assert SECRET_SENTINEL not in response.text


@pytest.mark.parametrize(
    "body", [{}, {"address": ""}, {"address": "  \t\n"}, {"address": None}, {"address": 123}, {"address": "x" * 501}]
)
def test_invalid_input_is_rejected(client, resolver, body):
    """Check that malformed address requests are rejected."""
    response = client.post("/resolve", json=body)
    assert response.status_code == 422
    resolver.assert_not_called()


@pytest.mark.parametrize(
    "code,status,message",
    [
        (400, "invalid_address", "The address is ambiguous."),
        (404, "not_found", "No NYC property matched this address."),
        (502, "error", "GeoSearch is unavailable."),
        (504, "error", "GeoSearch timed out."),
    ],
)
def test_resolver_errors_use_stable_safe_schema(client, resolver, code, status, message):
    """Check consistent public responses for known resolver errors."""
    resolver.side_effect = geosearch.ResolverError(code, message, status)
    response = client.post("/resolve", json={"address": ADDRESS})
    assert response.status_code == code
    result = PropertyResolution.model_validate(response.json())
    assert result.input_address == ADDRESS
    assert result.status == status
    assert result.message == message
    assert result.bbl is None
    assert SECRET_SENTINEL not in response.text


def test_unexpected_error_never_returns_exception_or_key(client, resolver):
    """Check unexpected errors do not expose private details."""
    resolver.side_effect = RuntimeError(SECRET_SENTINEL)
    response = client.post("/resolve", json={"address": ADDRESS})
    assert response.status_code == 500
    assert response.json()["message"] == "An unexpected property resolver error occurred."
    assert SECRET_SENTINEL not in response.text


def test_docs_are_available_without_key(client):
    """Check local API documentation is available without a key."""
    assert client.get("/docs").status_code == 200
    assert "/resolve" in client.get("/openapi.json").json()["paths"]
