"""Resolve full NYC street addresses with public NYC GeoSearch."""

import re

import requests
from pydantic import ValidationError

from data.normalization.identifiers import normalize_borough

from .config import REQUEST_TIMEOUT_SECONDS, SEARCH_URL
from .schemas import PropertyResolution, ResolutionStatus, ResolveAddressRequest

BOROUGHS = {
    "1": "MANHATTAN",
    "2": "BRONX",
    "3": "BROOKLYN",
    "4": "QUEENS",
    "5": "STATEN ISLAND",
}
STREET_ENDINGS = {
    "ST": "STREET",
    "AVE": "AVENUE",
    "RD": "ROAD",
    "BLVD": "BOULEVARD",
    "PL": "PLACE",
    "DR": "DRIVE",
    "CT": "COURT",
    "LN": "LANE",
    "PKWY": "PARKWAY",
    "TER": "TERRACE",
}


class ResolverError(RuntimeError):
    def __init__(self, status_code: int, message: str, status: ResolutionStatus = "error"):
        """Store the HTTP code, public status, and safe error message."""
        super().__init__(message)
        self.status_code = status_code
        self.status = status
        self.message = message


def _malformed() -> ResolverError:
    """Create the error used for an invalid GeoSearch response."""
    return ResolverError(502, "GeoSearch returned a malformed location response.")


def _street(value: str) -> str:
    """Standardize street names before comparing address matches."""
    text = re.sub(r"(?<=\d)(?:ST|ND|RD|TH)\b", "", value.upper().strip())
    words = text.split()
    if words:
        words[0] = {"E": "EAST", "W": "WEST", "N": "NORTH", "S": "SOUTH"}.get(words[0], words[0])
        words[-1] = STREET_ENDINGS.get(words[-1], words[-1])
    return " ".join(words)


def _input_parts(address: str) -> tuple[str, str, str | None, str | None]:
    """Parse the house number, street, borough, and ZIP from an address."""
    parts = [part.strip() for part in address.split(",")]
    street_part = parts[0].upper()
    city = None
    if len(parts) == 1:
        city = re.search(
            r"\s+(NEW YORK|BROOKLYN|QUEENS|BRONX|STATEN ISLAND)\s+NY(?:\s+\d{5})?$",
            street_part,
        )
        if city:
            street_part = street_part[: city.start()]
    match = re.fullmatch(r"([0-9][A-Z0-9-]*)\s+(.+)", street_part)
    if not match:
        raise ResolverError(400, "Provide a NYC street address with a house number.", "invalid_address")
    borough = None
    for part in parts[1:]:
        value, status = normalize_borough(part)
        if status == "VALID":
            borough = value
            break
    if borough is None and any(part.upper() == "NEW YORK" for part in parts[1:]):
        borough = "MANHATTAN"
    if borough is None and city:
        borough = "MANHATTAN" if city[1] == "NEW YORK" else normalize_borough(city[1])[0]
    postal_match = re.search(r"\b(\d{5})(?:-\d{4})?\s*$", address)
    return match[1], _street(match[2]), borough, postal_match[1] if postal_match else None


def _property(address: str, feature: dict) -> PropertyResolution:
    """Convert one GeoSearch feature into validated property fields."""
    props = feature["properties"]
    addendum = props.get("addendum") or {}
    if not isinstance(addendum, dict) or not isinstance(addendum.get("pad", {}), dict):
        raise _malformed()
    bbl = addendum.get("pad", {}).get("bbl")
    if bbl is not None and (
        not isinstance(bbl, str) or not re.fullmatch(r"[1-5]\d{9}", bbl) or int(bbl[1:6]) == 0 or int(bbl[6:]) == 0
    ):
        raise _malformed()
    borough, status = normalize_borough(props.get("borough"))
    if props.get("borough") and status != "VALID":
        raise _malformed()
    if bbl and borough and borough != BOROUGHS[bbl[0]]:
        raise _malformed()
    borough = borough or (BOROUGHS[bbl[0]] if bbl else None)
    geometry = feature.get("geometry")
    if geometry is not None and (not isinstance(geometry, dict) or geometry.get("type") != "Point"):
        raise _malformed()
    coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
    if coordinates is not None and (
        geometry.get("type") != "Point" or not isinstance(coordinates, list) or len(coordinates) != 2
    ):
        raise _malformed()
    try:
        return PropertyResolution(
            input_address=address,
            normalized_address=f"{props['housenumber']} {props['street']}",
            borough=borough,
            borough_code=bbl[0] if bbl else next((code for code, name in BOROUGHS.items() if name == borough), None),
            block=str(int(bbl[1:6])) if bbl else None,
            lot=str(int(bbl[6:])) if bbl else None,
            bbl=bbl,
            longitude=coordinates[0] if coordinates else None,
            latitude=coordinates[1] if coordinates else None,
            status="resolved",
            message=None if bbl else "GeoSearch matched the address without a property BBL.",
        )
    except (ValidationError, ValueError, TypeError):
        raise _malformed() from None


def _parse_search(address: str, payload: object) -> PropertyResolution:
    """Keep exact address matches and reject results for multiple properties."""
    if (
        not isinstance(payload, dict)
        or payload.get("type") != "FeatureCollection"
        or not isinstance(payload.get("features"), list)
    ):
        raise _malformed()
    number, street, borough, postal = _input_parts(address)
    matches = []
    for feature in payload["features"]:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            raise _malformed()
        props = feature["properties"]
        if str(props.get("housenumber", "")).upper() != number or not isinstance(props.get("street"), str):
            continue
        if _street(props["street"]) != street:
            continue
        if postal and str(props.get("postalcode", "")) != postal:
            continue
        result = _property(address, feature)
        if borough and result.borough != borough:
            continue
        matches.append(result)
    if not matches:
        raise ResolverError(404, "No NYC property matched this address.", "not_found")
    bbls = {match.bbl for match in matches}
    if len(bbls) != 1 or (None in bbls and len(matches) > 1):
        raise ResolverError(
            400, "The address matches multiple properties. Add a borough or ZIP code.", "invalid_address"
        )
    return matches[0]


def resolve_address(address: str) -> PropertyResolution:
    """Call GeoSearch and return one matching NYC property."""
    try:
        address = ResolveAddressRequest(address=address).address
    except ValidationError:
        raise ResolverError(400, "Provide a nonempty NYC address.", "invalid_address") from None
    _input_parts(address)
    try:
        response = requests.get(SEARCH_URL, params={"text": address}, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.Timeout:
        raise ResolverError(504, "GeoSearch timed out. Try again later.") from None
    except requests.RequestException:
        raise ResolverError(502, "GeoSearch is unavailable.") from None
    try:
        return _parse_search(address, response.json())
    except ValueError:
        raise _malformed() from None
