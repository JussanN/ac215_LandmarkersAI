"""Unit tests for GeoSearch address resolution logic."""

from unittest.mock import Mock, patch
import pytest
import requests

from services.property_resolver.geosearch import (
    ResolverError,
    _input_parts,
    _malformed,
    _street,
    resolve_address,
)


class TestGeoSearchUnit:
    """Unit tests for GeoSearch utility functions and resolution logic."""

    def test_street_normalization(self):
        assert _street("420 W 20th St") == "420 W 20 STREET"
        assert _street("100 E 42nd Ave") == "100 E 42 AVENUE"
        assert _street("15 N Main Rd") == "15 N MAIN ROAD"
        assert _street("5 S Grand Blvd") == "5 S GRAND BOULEVARD"
        assert _street("12 Broadway") == "12 BROADWAY"

    def test_input_parts_parsing_comma_separated(self):
        house, street, boro, zipcode = _input_parts(
            "420 West 20th Street, Manhattan, NY 10011"
        )
        assert house == "420"
        assert "WEST 20 STREET" in street

    def test_input_parts_parsing_single_string(self):
        house, street, boro, zipcode = _input_parts(
            "350 5th Ave New York NY 10118"
        )
        assert house == "350"
        assert "5 AVENUE" in street

    def test_resolver_error_attributes(self):
        err = ResolverError(status_code=404, message="Not found", status="not_found")
        assert err.status_code == 404
        assert err.message == "Not found"
        assert err.status == "not_found"

    def test_malformed_helper(self):
        err = _malformed()
        assert err.status_code == 502
        assert "malformed" in err.message.lower()

    @patch("services.property_resolver.geosearch.requests.get")
    def test_resolve_address_success(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [-74.0039, 40.7448],
                    },
                    "properties": {
                        "housenumber": "420",
                        "street": "WEST 20 STREET",
                        "borough": "MANHATTAN",
                        "postalcode": "10011",
                        "addendum": {
                            "pad": {
                                "bbl": "1007177504"
                            }
                        },
                    },
                }
            ],
        }
        mock_get.return_value = mock_response

        res = resolve_address("420 West 20th Street, New York, NY")

        assert res.status == "resolved"
        assert res.bbl == "1007177504"
        assert res.borough == "MANHATTAN"
        assert res.block == "717"
        assert res.lot == "7504"

    @patch("services.property_resolver.geosearch.requests.get")
    def test_resolve_address_not_found(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "type": "FeatureCollection",
            "features": [],
        }
        mock_get.return_value = mock_response

        with pytest.raises(ResolverError) as exc_info:
            resolve_address("999 Nonexistent Blvd, Nowhere, NY")

        assert exc_info.value.status_code == 404
        assert exc_info.value.status == "not_found"

    @patch("services.property_resolver.geosearch.requests.get")
    def test_resolve_address_geosearch_timeout(self, mock_get):
        mock_get.side_effect = requests.Timeout("Connection timed out")

        with pytest.raises(ResolverError) as exc_info:
            resolve_address("420 West 20th Street, New York, NY")
        assert exc_info.value.status_code == 504