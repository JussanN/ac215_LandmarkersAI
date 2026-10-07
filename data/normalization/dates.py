"""Parse ISO source dates explicitly, retaining invalid and missing inputs."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class ParsedDate(BaseModel):
    raw: str | None
    parsed_date: date | None = None
    parsed_datetime: datetime | None = None
    parse_status: Literal["VALID", "MISSING", "INVALID"]


def normalize_date(value: str | None) -> ParsedDate:
    if value is None or not value.strip():
        return ParsedDate(raw=value, parse_status="MISSING")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return ParsedDate(raw=value, parse_status="INVALID")
    return ParsedDate(
        raw=value, parsed_date=parsed.date(), parsed_datetime=parsed, parse_status="VALID",
    )
