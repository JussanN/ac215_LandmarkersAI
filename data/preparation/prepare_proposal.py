"""Turn an address and proposed work into model-ready input fields."""

import pandas as pd

from data.normalization.worktypes import work_feature_tokens
from data.query.buildings import get_buildings_by_bbl, get_buildings_by_property
from data.query.csv_store import load_prepared_buildings
from services.property_resolver import geosearch
from services.property_resolver.schemas import PropertyResolution

UNKNOWN = "UNKNOWN"
DESIGNATION_FEATURES = {
    "feature_is_individual_landmark": "is_individual_landmark",
    "feature_is_historic_district": "is_historic_district",
    "feature_is_scenic_landmark": "is_scenic_landmark",
}


def _lookup_buildings(property_info, buildings: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Match the exact property; use borough/block/lot if BBL is unavailable."""
    if property_info.bbl:
        matches = get_buildings_by_bbl(property_info.bbl, data=buildings)
        if not matches.empty:
            return matches, "BBL"
    if property_info.borough and property_info.block and property_info.lot:
        matches = get_buildings_by_property(
            property_info.borough, property_info.block, property_info.lot,
            data=buildings,
        )
        if not matches.empty:
            return matches, "BOROUGH_BLOCK_LOT"
    return buildings.iloc[0:0].copy(), "NO_MATCH"


def _flag_value(matches: pd.DataFrame, column: str) -> str:
    """Combine matched building flags, leaving disagreement as unknown."""
    values = {str(value).upper() for value in matches[column].dropna()}
    if "TRUE" in values:
        return "True"
    if values == {"FALSE"}:
        return "False"
    return UNKNOWN


def _list_values(matches: pd.DataFrame, column: str) -> list[str]:
    """Collect unique semicolon-separated values from building matches."""
    values = set()
    for cell in matches[column].dropna():
        values.update(value.strip() for value in str(cell).split(";") if value.strip())
    return sorted(values)


def prepare_proposal(
    address: str, proposed_work: str, *, property_info: PropertyResolution | None = None
) -> dict:
    """Build features with the caller’s resolved property, or resolve it for standalone callers."""
    if property_info is None:
        property_info = geosearch.resolve_address(address)

    can_lookup = bool(
        property_info.bbl
        or (property_info.borough and property_info.block and property_info.lot)
    )
    if can_lookup:
        matches, lookup_method = _lookup_buildings(
            property_info, load_prepared_buildings()
        )
    else:
        matches, lookup_method = pd.DataFrame(), "NO_MATCH"

    # matches, lookup_method = pd.DataFrame(), "NO_MATCH" ## TODO: MEGHAN 

    model_inputs = {
        "feature_work_tokens": work_feature_tokens(proposed_work),
        "feature_borough": property_info.borough or UNKNOWN,
        "feature_borough_block": (
            f"{property_info.borough}:{property_info.block}"
            if property_info.borough and property_info.block else UNKNOWN
        ),
        **{
            feature: _flag_value(matches, column) if not matches.empty else UNKNOWN
            for feature, column in DESIGNATION_FEATURES.items()
        },
    }

    return {
        "property": {
            "input_address": property_info.input_address,
            "resolved_address": property_info.normalized_address,
            "borough": property_info.borough,
            "block": property_info.block,
            "lot": property_info.lot,
            "bbl": property_info.bbl,
            "latitude": property_info.latitude,
            "longitude": property_info.longitude,
        },
        "lookup": {
            "method": lookup_method,
            "lpc_match_found": not matches.empty,
            "matching_record_count": len(matches),
            "designation_types": _list_values(matches, "designation_types")
            if not matches.empty else [],
            "designation_names": _list_values(matches, "designation_names")
            if not matches.empty else [],
        },
        "model_inputs": model_inputs,
    }
