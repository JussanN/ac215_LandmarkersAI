"""Stable property context for later application components."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class PropertyContext(BaseModel):
    input_address: str
    resolved_address: str | None = None
    borough: str | None = None
    block: str | None = None
    lot: str | None = None
    bbl: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    lookup_method: Literal["BBL", "BOROUGH_BLOCK_LOT", "NO_MATCH"] = "NO_MATCH"
    lpc_match_found: bool = False
    is_lpc_designated: bool = False
    is_individual_landmark: bool = False
    is_in_historic_district: bool = False
    landmark_names: list[str] = Field(default_factory=list)
    historic_district_names: list[str] = Field(default_factory=list)
    matching_record_count: int = 0
    matching_records: list[dict[str, Any]] = Field(default_factory=list)
    status: Literal["OK", "ADDRESS_NOT_RESOLVED"]
    message: str | None = None
