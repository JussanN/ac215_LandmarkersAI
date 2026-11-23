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
