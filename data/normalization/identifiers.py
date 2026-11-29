"""Normalize lookup identifiers without changing their source values."""

from typing import Literal

from pydantic import BaseModel

Borough = Literal["MANHATTAN", "BRONX", "BROOKLYN", "QUEENS", "STATEN ISLAND"]
IdentifierStatus = Literal["VALID", "MISSING", "INVALID", "PLACEHOLDER"]
BOROUGH_ALIASES = {
    "MANHATTAN": "MANHATTAN",
    "MN": "MANHATTAN",
    "1": "MANHATTAN",
    "BRONX": "BRONX",
    "THE BRONX": "BRONX",
    "BX": "BRONX",
    "2": "BRONX",
    "BROOKLYN": "BROOKLYN",
    "BK": "BROOKLYN",
    "3": "BROOKLYN",
    "QUEENS": "QUEENS",
    "QN": "QUEENS",
    "4": "QUEENS",
    "STATEN ISLAND": "STATEN ISLAND",
    "SI": "STATEN ISLAND",
    "5": "STATEN ISLAND",
}


class PropertyIdentifiers(BaseModel):
    borough_raw: object = None
    block_raw: object = None
    lot_raw: object = None
    bbl_raw: object = None
    borough: Borough | None = None
    block: str | None = None
    lot: str | None = None
    bbl: str | None = None
    borough_status: IdentifierStatus
    block_status: IdentifierStatus
    lot_status: IdentifierStatus
    borough_block: str | None = None


def normalize_borough(value: object) -> tuple[Borough | None, IdentifierStatus]:
    """Map a source borough value to a standard borough name and status."""
    if value is None or isinstance(value, str) and not value.strip():
        return None, "MISSING"
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None, "INVALID"
    text = " ".join(str(value).split()).upper()
    borough = BOROUGH_ALIASES.get(text)
    return borough, "VALID" if borough else "INVALID"


def normalize_digits(value: object) -> tuple[str | None, IdentifierStatus]:
    """Strip leading zeros from a numeric identifier and report invalid values."""
    if value is None or isinstance(value, str) and not value.strip():
        return None, "MISSING"
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None, "INVALID"
    text = str(value).strip()
    if not text.isascii() or not text.isdigit():
        return None, "INVALID"
    digits = text.lstrip("0")
    return (digits, "VALID") if digits else (None, "PLACEHOLDER")


def normalize_identifiers(
    borough: object,
    block: object,
    lot: object = None,
    bbl: object = None,
) -> PropertyIdentifiers:
    """Normalize property identifiers while retaining the original values."""
    canonical_borough, borough_status = normalize_borough(borough)
    canonical_block, block_status = normalize_digits(block)
    canonical_lot, lot_status = normalize_digits(lot)
    return PropertyIdentifiers(
        borough_raw=borough,
        block_raw=block,
        lot_raw=lot,
        bbl_raw=bbl,
        borough=canonical_borough,
        block=canonical_block,
        lot=canonical_lot,
        bbl=None if bbl is None or str(bbl).strip() == "" else str(bbl),
        borough_status=borough_status,
        block_status=block_status,
        lot_status=lot_status,
        borough_block=f"{canonical_borough}:{canonical_block}" if canonical_borough and canonical_block else None,
    )
