"""Unit tests for identifier normalization utilities.

Tests normalize_borough, normalize_digits, and normalize_identifiers in isolation.
"""

from data.normalization.identifiers import (
    normalize_borough,
    normalize_digits,
    normalize_identifiers,
)


class TestBoroughNormalization:
    """Unit tests for borough mapping and validation."""

    def test_valid_borough_names(self):
        borough, status = normalize_borough("Manhattan")
        assert borough == "MANHATTAN"
        assert status == "VALID"


class TestDigitsNormalization:
    """Unit tests for numeric block and lot cleaning."""

    def test_strip_leading_zeros(self):
        assert normalize_digits("00123") == ("123", "VALID")

class TestPropertyIdentifiers:
    """Unit tests for compound property identifiers."""

    def test_normalize_identifiers_valid(self):
        result = normalize_identifiers(
            borough="1",
            block="00717",
            lot="07504",
            bbl="1007177504",
        )
        assert result.borough == "MANHATTAN"
        assert result.block == "717"
        assert result.lot == "7504"
        assert result.bbl == "1007177504"
        assert result.borough_block == "MANHATTAN:717"
        assert result.borough_status == "VALID"
        assert result.block_status == "VALID"
        assert result.lot_status == "VALID"

