"""Address -> existing resolver -> existing LPC query helpers -> context."""

import json

import duckdb
import pandas as pd

from data.query import buildings
from data.query.connection import get_connection
from services.property_resolver import geoclient

from .schemas import PropertyContext

LPC_BOROUGHS = {
    "MANHATTAN": "MN", "BRONX": "BX", "BROOKLYN": "BK",
    "QUEENS": "QN", "STATEN ISLAND": "SI",
}
BOROUGH_CODES = {"1": "MN", "2": "BX", "3": "BK", "4": "QN", "5": "SI"}
NON_DISTRICT_LABELS = {"individual landmark", "scenic landmark"}


def _name(value: object) -> str | None:
    # The actual LPC name columns use the string '0' for no designation name.
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text != "0" else None


def _summary(records: list[dict]) -> dict:
    landmark_names = set()
    district_names = set()
    individual = False
    scenic = False
    for record in records:
        names = {_name(record.get(field)) for field in ("lm_orig", "lm_new")} - {None}
        landmark_names.update(names)
        district = _name(record.get("hist_dist"))
        label = district.casefold() if district else None
        if label == "scenic landmark":
            scenic = True
        elif label == "individual landmark" or names:
            individual = True
        if district and label not in NON_DISTRICT_LABELS:
            district_names.add(district)
    return {
        "is_lpc_designated": individual or scenic or bool(district_names),
        "is_individual_landmark": individual,
        "is_in_historic_district": bool(district_names),
        "landmark_names": sorted(landmark_names),
        "historic_district_names": sorted(district_names),
    }


def _lookup(property_info, connection, borough_code):
    if property_info.bbl:
        result = buildings.get_buildings_by_bbl(property_info.bbl, connection=connection)
        if not result.empty:
            return result, "BBL"
    if borough_code and property_info.block and property_info.lot:
        # Exact Phase 1C queries are retained. The source has both BK and bk;
        # include both case variants without rewriting storage or query SQL.
        results = [
            buildings.get_buildings_by_property(
                variant, property_info.block, property_info.lot, connection=connection
            )
            for variant in (borough_code, borough_code.lower())
        ]
        result = pd.concat(results, ignore_index=True)
        if not result.empty:
            return result, "BOROUGH_BLOCK_LOT"
    return pd.DataFrame(), "NO_MATCH"


def get_property_context(
    address: str, *, connection: duckdb.DuckDBPyConnection | None = None,
) -> PropertyContext:
    """Preserve all matching source rows; a successful resolution may have no LPC match.

    Caller-provided connections remain open. Missing/unreadable data raises the
    existing query-layer error rather than pretending the property was not found.
    """
    try:
        property_info = geoclient.resolve_address(address)
    except geoclient.ResolverError as error:
        return PropertyContext(
            input_address=address, status="ADDRESS_NOT_RESOLVED", message=error.message
        )
    identity = {
        "input_address": property_info.input_address,
        "resolved_address": property_info.normalized_address,
        "borough": property_info.borough,
        "block": property_info.block,
        "lot": property_info.lot,
        "bbl": property_info.bbl,
        "latitude": property_info.latitude,
        "longitude": property_info.longitude,
    }
    if property_info.status != "resolved":
        return PropertyContext(
            **identity, status="ADDRESS_NOT_RESOLVED", message=property_info.message
        )

    borough_code = BOROUGH_CODES.get(property_info.borough_code)
    if borough_code is None and property_info.borough:
        borough_code = LPC_BOROUGHS.get(property_info.borough.strip().upper())
    if not property_info.bbl and not (borough_code and property_info.block and property_info.lot):
        return PropertyContext(
            **identity, status="OK",
            message="The resolved identity lacks complete property identifiers for an LPC lookup.",
        )

    owned = connection is None
    if owned:
        connection = get_connection()
    try:
        frame, method = _lookup(property_info, connection, borough_code)
    finally:
        if owned:
            connection.close()
    # Pandas converts DuckDB's nested geometry arrays and missing values to
    # JSON-compatible lists/dicts/nulls while retaining every source column.
    records = json.loads(frame.to_json(orient="records", double_precision=15))
    return PropertyContext(
        **identity,
        lookup_method=method,
        lpc_match_found=bool(records),
        matching_record_count=len(records),
        matching_records=records,
        **_summary(records),
        status="OK",
        message=None if records else "No matching record in the local LPC building/designation dataset.",
    )
