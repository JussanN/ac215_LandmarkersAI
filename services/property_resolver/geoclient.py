"""Full-address search through the NYC Geoclient V2 public gateway."""

import re

import requests
from pydantic import ValidationError

from .config import ConfigurationError, get_settings
from .schemas import PropertyResolution, ResolutionStatus, ResolveAddressRequest

BOROUGHS = {
    "1": "MANHATTAN",
    "2": "BRONX",
    "3": "BROOKLYN",
    "4": "QUEENS",
    "5": "STATEN ISLAND",
}


class ResolverError(RuntimeError):
    """Only sanitized, application-owned messages belong in this exception."""

    def __init__(
        self, status_code: int, message: str, status: ResolutionStatus = "error"
    ):
        super().__init__(message)
        self.status_code = status_code
        self.status = status
        self.message = message


def _malformed() -> ResolverError:
    return ResolverError(502, "Geoclient returned an incomplete or malformed property response.")


def _text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise _malformed()
    return str(value).strip() or None


def _property_result(address: str, data: dict) -> PropertyResolution:
    # Function 1B has separate street and tax-lot return codes. A street
    # match alone does not prove that a property exists.
    property_code = _text(data.get("geosupportReturnCode2") or data.get("returnCode1a"))
    if property_code is not None and property_code not in {"00", "01"}:
        raise ResolverError(404, "No NYC property matched this address.", "not_found")
    bbl = _text(data.get("bbl"))
    if not bbl or not re.fullmatch(r"[1-5][0-9]{9}", bbl):
        raise _malformed()
    # DCP defines BBL as 1 borough digit + 5 block digits + 4 lot digits.
    # Fill omitted components only from the authoritative returned BBL.
    components = (bbl[0], str(int(bbl[1:6])), str(int(bbl[6:])))
    if "0" in components[1:]:
        raise _malformed()
    for field, expected in zip(("bblBoroughCode", "bblTaxBlock", "bblTaxLot"), components):
        value = _text(data.get(field))
        if value is not None and (
            not re.fullmatch(r"[0-9]+", value) or str(int(value)) != expected
        ):
            raise _malformed()

    borough_code, block, lot = components
    borough = BOROUGHS[borough_code]
    returned_borough = _text(data.get("firstBoroughName"))
    if returned_borough:
        normalized_borough = " ".join(returned_borough.upper().split())
        if normalized_borough == "THE BRONX":
            normalized_borough = "BRONX"
        if normalized_borough != borough:
            raise _malformed()
    house_number = _text(data.get("houseNumber"))
    street = _text(data.get("firstStreetNameNormalized"))
    normalized_address = (
        " ".join(f"{house_number} {street}".split()) if house_number and street else None
    )
    try:
        return PropertyResolution(
            input_address=address,
            normalized_address=normalized_address,
            borough=borough,
            borough_code=borough_code,
            block=block,
            lot=lot,
            bbl=bbl,
            latitude=data.get("latitude"),
            longitude=data.get("longitude"),
            status="resolved",
        )
    except ValidationError:
        raise _malformed() from None


def _parse_search(address: str, payload: object) -> PropertyResolution:
    if not isinstance(payload, dict) or payload.get("status") not in ("OK", "REJECTED"):
        raise _malformed()
    results = payload.get("results")
    if not isinstance(results, list):
        raise _malformed()
    for result in results:
        if not isinstance(result, dict) or result.get("status") not in (
            "EXACT_MATCH", "POSSIBLE_MATCH", "REJECTED"
        ):
            raise _malformed()
    matches = [r for r in results if r["status"] == "EXACT_MATCH"]
    if payload["status"] == "REJECTED" or not results:
        raise ResolverError(404, "No NYC property matched this address.", "not_found")
    if len(matches) != 1:
        if any(r["status"] != "REJECTED" for r in results):
            raise ResolverError(
                400, "The address is ambiguous. Include a borough or ZIP code and try again.",
                "invalid_address",
            )
        raise ResolverError(404, "No NYC property matched this address.", "not_found")
    data = matches[0].get("response")
    if not isinstance(data, dict):
        raise _malformed()
    return _property_result(address, data)


def resolve_address(address: str) -> PropertyResolution:
    """Resolve a single unambiguous property; never return upstream diagnostics."""
    try:
        address = ResolveAddressRequest(address=address).address
    except ValidationError:
        raise ResolverError(400, "Provide a nonempty NYC address.", "invalid_address") from None
    try:
        settings = get_settings()
    except ConfigurationError as error:
        raise ResolverError(500, str(error)) from None
    try:
        response = requests.get(
            settings.search_url,
            params={"input": address},
            headers={"Ocp-Apim-Subscription-Key": settings.api_key, "Accept": "application/json"},
            timeout=settings.timeout,
        )
        response.raise_for_status()
    except requests.Timeout:
        raise ResolverError(504, "Geoclient timed out. Try again later.") from None
    except requests.RequestException:
        raise ResolverError(502, "Geoclient is unavailable or rejected the upstream request.") from None
    try:
        payload = response.json()
    except ValueError:
        raise _malformed() from None
    return _parse_search(address, payload)
