"""The stable application contract, independent of Geoclient's raw JSON."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Address = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=500)
]
ResolutionStatus = Literal["resolved", "invalid_address", "not_found", "error"]


class ResolveAddressRequest(BaseModel):
    address: Address


class PropertyResolution(BaseModel):
    input_address: str
    normalized_address: str | None = None
    borough: str | None = None
    borough_code: str | None = None
    block: str | None = None
    lot: str | None = None
    bbl: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    source: Literal["NYC Geoclient V2"] = "NYC Geoclient V2"
    status: ResolutionStatus
    message: str | None = None
