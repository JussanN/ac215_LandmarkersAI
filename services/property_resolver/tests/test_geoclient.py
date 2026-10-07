"""Synthetic fixtures follow the documented V2 search response envelope."""

from copy import deepcopy
from unittest.mock import Mock

import pytest
import requests
from dotenv import load_dotenv

from .. import config, geoclient
from ..schemas import PropertyResolution

ADDRESS = "123 Example Street, Manhattan, NY"
TEST_KEY = "mock-subscription-placeholder"


@pytest.fixture
def payload():
    return {
        "status": "OK",
        "input": ADDRESS,
        "results": [{
            "status": "EXACT_MATCH",
            "level": "0",
            "response": {
                "houseNumber": "123",
                "firstStreetNameNormalized": "EXAMPLE   STREET",
                "firstBoroughName": "Manhattan",
                "bblBoroughCode": "1",
                "bblTaxBlock": "00123",
                "bblTaxLot": "0004",
                "bbl": "1001230004",
                "geosupportReturnCode": "01",
                "geosupportReturnCode2": "00",
                "latitude": 40.75,
                "longitude": -73.98,
                "message": TEST_KEY,  # Raw diagnostic fields must be discarded.
            },
        }],
    }


@pytest.fixture
def upstream(monkeypatch, payload):
    monkeypatch.setattr(geoclient, "get_settings", lambda: config.Settings(api_key=TEST_KEY))
    response = Mock()
    response.json.return_value = payload
    get = Mock(return_value=response)
    monkeypatch.setattr(geoclient.requests, "get", get)
    return get, response


def test_resolution_maps_fields_and_authentication(upstream):
    get, response = upstream
    result = geoclient.resolve_address(ADDRESS)
    assert result.model_dump() == {
        "input_address": ADDRESS,
        "normalized_address": "123 EXAMPLE STREET",
        "borough": "MANHATTAN",
        "borough_code": "1",
        "block": "123",
        "lot": "4",
        "bbl": "1001230004",
        "latitude": 40.75,
        "longitude": -73.98,
        "source": "NYC Geoclient V2",
        "status": "resolved",
        "message": None,
    }
    assert PropertyResolution.model_validate(result.model_dump()) == result
    response.raise_for_status.assert_called_once_with()
    get.assert_called_once_with(
        "https://api.nyc.gov/geoclient/v2/search",
        params={"input": ADDRESS},
        headers={"Ocp-Apim-Subscription-Key": TEST_KEY, "Accept": "application/json"},
        timeout=20,
    )
    assert TEST_KEY not in result.model_dump_json()


@pytest.mark.parametrize("status,results", [("REJECTED", []), ("OK", []), (
    "REJECTED", [{"status": "REJECTED", "response": {"message": TEST_KEY}}]
)])
def test_no_match(upstream, status, results):
    upstream[1].json.return_value = {"status": status, "results": results}
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 404
    assert caught.value.status == "not_found"
    assert TEST_KEY not in str(caught.value)


@pytest.mark.parametrize("payload", [None, [], {}, {"status": "OK"},
    {"status": {}, "results": []}, {"status": "OK", "results": [None]},
    {"status": "OK", "results": [{"status": []}]},
    {"status": "OK", "results": [{"status": "EXACT_MATCH", "response": None}]},
])
def test_malformed_response(upstream, payload):
    upstream[1].json.return_value = payload
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 502


def test_non_json_response(upstream):
    upstream[1].json.side_effect = ValueError(TEST_KEY)
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 502
    assert TEST_KEY not in str(caught.value)


@pytest.mark.parametrize("error,code", [
    (requests.Timeout(TEST_KEY), 504),
    (requests.ConnectionError(TEST_KEY), 502),
])
def test_request_failure_is_sanitized(upstream, error, code):
    upstream[0].side_effect = error
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == code
    assert TEST_KEY not in str(caught.value)


def test_http_failure_is_sanitized(upstream):
    upstream[1].raise_for_status.side_effect = requests.HTTPError(TEST_KEY)
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 502
    assert TEST_KEY not in str(caught.value)
    upstream[1].json.assert_not_called()


def test_missing_key_fails_before_network(monkeypatch):
    get = Mock()
    monkeypatch.setattr(geoclient.requests, "get", get)
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 500
    assert "GEOCLIENT_API_KEY is not configured" in str(caught.value)
    get.assert_not_called()


def test_service_local_dotenv_and_environment_precedence(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(f"GEOCLIENT_API_KEY={TEST_KEY}\n")
    monkeypatch.setattr(config, "ENV_FILE", env_file)
    monkeypatch.setattr(config, "load_dotenv", load_dotenv)
    # Restore the environment even though dotenv (rather than monkeypatch) sets it.
    monkeypatch.setenv("GEOCLIENT_API_KEY", "")
    monkeypatch.delenv("GEOCLIENT_API_KEY")
    assert config.get_settings().api_key == TEST_KEY
    assert TEST_KEY not in repr(config.get_settings())
    monkeypatch.setenv("GEOCLIENT_API_KEY", "environment-placeholder")
    assert config.get_settings().api_key == "environment-placeholder"


def test_missing_authoritative_bbl_is_upstream_error(upstream, payload):
    del payload["results"][0]["response"]["bbl"]
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 502


def test_bbl_components_fallback_and_absent_optional_fields(upstream, payload):
    data = payload["results"][0]["response"]
    for field in ("bblBoroughCode", "bblTaxBlock", "bblTaxLot", "firstBoroughName",
                  "latitude", "longitude", "houseNumber", "firstStreetNameNormalized"):
        del data[field]
    result = geoclient.resolve_address(ADDRESS)
    assert (result.borough, result.borough_code, result.block, result.lot) == (
        "MANHATTAN", "1", "123", "4"
    )
    assert result.latitude is result.longitude is result.normalized_address is None


@pytest.mark.parametrize("field,value", [
    ("bbl", "0000000000"), ("bbl", "invalid"), ("bblTaxBlock", "999"),
    ("bblTaxLot", "wrong"), ("firstBoroughName", "QUEENS"), ("latitude", "not-a-number"),
    ("longitude", 200), ("latitude", float("nan")),
])
def test_invalid_or_conflicting_property_fields(upstream, payload, field, value):
    payload["results"][0]["response"][field] = value
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 502


@pytest.mark.parametrize("code,name", list(geoclient.BOROUGHS.items()))
def test_borough_normalization(upstream, payload, code, name):
    data = payload["results"][0]["response"]
    data.update(bbl=f"{code}001230004", bblBoroughCode=code, firstBoroughName=name.lower())
    assert geoclient.resolve_address(ADDRESS).borough == name


def test_street_match_without_tax_lot_is_not_a_property_match(upstream, payload):
    payload["results"][0]["response"]["geosupportReturnCode2"] = "32"
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 404


@pytest.mark.parametrize("possible_only", [True, False])
def test_ambiguous_results_are_not_guessed(upstream, payload, possible_only):
    if possible_only:
        payload["results"][0]["status"] = "POSSIBLE_MATCH"
    else:
        payload["results"].append(deepcopy(payload["results"][0]))
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address(ADDRESS)
    assert caught.value.status_code == 400
    assert caught.value.status == "invalid_address"


def test_invalid_input_does_not_call_upstream(upstream):
    with pytest.raises(geoclient.ResolverError) as caught:
        geoclient.resolve_address("  ")
    assert caught.value.status_code == 400
    upstream[0].assert_not_called()
