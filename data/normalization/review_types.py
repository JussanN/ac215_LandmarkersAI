"""Expose proposed review labels while blocking draft mappings from training."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ReviewType = Literal["STAFF", "COMMISSION"]


class ReviewMappingEntry(BaseModel):
    source_value: str
    proposed_review_type: ReviewType | None
    category: Literal["PERMIT", "REPORT", "ADMINISTRATIVE", "AMBIGUOUS"]
    rationale: str
    observed_count: int
    source_urls: list[str] = Field(default_factory=list)


class ReviewMapping(BaseModel):
    version: str
    state: Literal["draft", "approved"]
    entries: list[ReviewMappingEntry]

    @model_validator(mode="after")
    def unique_sources(self):
        """Reject review mappings with duplicate source values."""
        values = [entry.source_value for entry in self.entries]
        if len(values) != len(set(values)):
            raise ValueError("Review mapping has duplicate source categories")
        return self


class ReviewLabel(BaseModel):
    regulation_type_raw: str | None
    proposed_review_type: ReviewType | None = None
    review_type: ReviewType | None = None
    review_type_mapping_status: Literal["DRAFT", "APPROVED", "UNAVAILABLE", "UNMAPPED", "MISSING"]
    review_type_mapping_version: str
    mapping_state: Literal["draft", "approved"]
    reason: str


@lru_cache(maxsize=1)
def load_review_mapping() -> ReviewMapping:
    """Load the approved or draft regulation-to-review mapping."""
    return ReviewMapping.model_validate_json(Path(__file__).with_name("review_type_mapping.json").read_text())


def normalize_review_type(
    value: str | None,
    *,
    mapping: ReviewMapping | None = None,
) -> ReviewLabel:
    """Map a source regulation type to a review label and mapping status."""
    mapping = load_review_mapping() if mapping is None else mapping
    entry = next((entry for entry in mapping.entries if entry.source_value == value), None)
    if value is None or not value.strip():
        status, reason = "MISSING", "No source regulation_type"
    elif entry is None:
        status, reason = "UNMAPPED", "Source category has not been reviewed"
    else:
        status = "DRAFT" if mapping.state == "draft" else "APPROVED" if entry.proposed_review_type else "UNAVAILABLE"
        reason = entry.rationale
    return ReviewLabel(
        regulation_type_raw=value,
        proposed_review_type=entry.proposed_review_type if entry else None,
        review_type=entry.proposed_review_type if entry and mapping.state == "approved" else None,
        review_type_mapping_status=status,
        review_type_mapping_version=mapping.version,
        mapping_state=mapping.state,
        reason=reason,
    )
