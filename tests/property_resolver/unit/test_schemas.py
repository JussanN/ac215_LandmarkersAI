"""Unit tests for Property Resolver Pydantic models and validation schemas."""

import pytest
from pydantic import ValidationError

try:
    from services.property_resolver.schemas import (
        PropertyResolution,
        ResolveAddressRequest,
    )
except ImportError:
    from property_resolver.schemas import (
        PropertyResolution,
        ResolveAddressRequest,
    )


class TestSchemas:
    """Unit tests for API request and response data contracts."""

    def test_valid_request(self):
        req = ResolveAddressRequest(address="420 West 20th Street, New York, NY")
        assert req.address == "420 West 20th Street, New York, NY"

    def test_empty_address_rejected(self):
        with pytest.raises(ValidationError):
            ResolveAddressRequest(address="")

    def test_whitespace_address_rejected(self):
        with pytest.raises(ValidationError):
            ResolveAddressRequest(address="   ")

    def test_valid_resolution_model(self):
        res = PropertyResolution(
            input_address="420 West 20th Street, New York, NY",
            normalized_address="420 WEST 20 STREET",
            borough="MANHATTAN",
            borough_code="1",
            block="717",
            lot="7504",
            bbl="1007177504",
            latitude=40.744897,
            longitude=-74.003911,
            status="resolved",
        )
        assert res.bbl == "1007177504"
        assert res.status == "resolved"
        assert res.borough == "MANHATTAN"
