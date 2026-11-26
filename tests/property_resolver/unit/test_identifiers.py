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

        borough, status = normalize_borough("brooklyn")
        assert borough == "BROOKLYN"
        assert status == "VALID"

        borough, status = normalize_borough("STATEN ISLAND")
        assert borough == "STATEN ISLAND"
        assert status == "VALID"

    def test_borough_aliases_and_codes(self):
        assert normalize_borough("MN") == ("MANHATTAN", "VALID")
        assert normalize_borough("1") == ("MANHATTAN", "VALID")
        assert normalize_borough("BX") == ("BRONX", "VALID")
        assert normalize_borough("2") == ("BRONX", "VALID")
        assert normalize_borough("BK") == ("BROOKLYN", "VALID")
        assert normalize_borough("3") == ("BROOKLYN", "VALID")
        assert normalize_borough("QN") == ("QUEENS", "VALID")
        assert normalize_borough("4") == ("QUEENS", "VALID")
        assert normalize_borough("SI") == ("STATEN ISLAND", "VALID")
        assert normalize_borough("5") == ("STATEN ISLAND", "VALID")

    def test_missing_and_empty_borough(self):
        assert normalize_borough(None) == (None, "MISSING")
        assert normalize_borough("") == (None, "MISSING")
        assert normalize_borough("   ") == (None, "MISSING")

    def test_invalid_borough(self):
        assert normalize_borough("NEW JERSEY") == (None, "INVALID")
        assert normalize_borough(99) == (None, "INVALID")


class TestDigitsNormalization:
    """Unit tests for numeric block and lot cleaning."""

    def test_strip_leading_zeros(self):
        assert normalize_digits("00123") == ("123", "VALID")
        assert normalize_digits("07504") == ("7504", "VALID")
        assert normalize_digits("1") == ("1", "VALID")
        assert normalize_digits(42) == ("42", "VALID")

    def test_placeholder_zeros(self):
        assert normalize_digits("0000") == (None, "PLACEHOLDER")
        assert normalize_digits("0") == (None, "PLACEHOLDER")

    def test_invalid_and_missing_digits(self):
        assert normalize_digits(None) == (None, "MISSING")
        assert normalize_digits("") == (None, "MISSING")
        assert normalize_digits("12A") == (None, "INVALID")
        assert normalize_digits("Block-10") == (None, "INVALID")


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
        
