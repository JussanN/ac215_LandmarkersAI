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
