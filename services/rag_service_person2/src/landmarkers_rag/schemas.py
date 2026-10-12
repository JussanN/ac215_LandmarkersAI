"""Typed boundary with Person 1; probabilities describe review routes only."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Chunk(StrictModel):
    chunk_id: str = Field(min_length=1)
    kind: Literal["rule", "permit"]
    text: str = Field(min_length=1, max_length=12000)
    source_id: str = Field(min_length=1)
    source_url: str
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    retrieved_at: str
    section: str | None = None
    section_title: str | None = None
    page_start: int | None = Field(default=None, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    effective_date: str | None = None
    docket: str | None = None
    borough: str | None = None
    district: str | None = None
    decision_date: str | None = None
    is_fixture: bool = False

    @field_validator("source_url")
    @classmethod
    def valid_url(cls, value):
        u = urlsplit(value)
        if u.scheme not in {"https", "http"} or not u.netloc or u.username or u.password:
            raise ValueError("source_url must be an HTTP(S) URL without credentials")
        return value

    @field_validator("retrieved_at")
    @classmethod
    def valid_timestamp(cls, value):
        if datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is None:
            raise ValueError("retrieved_at requires a timezone")
        return value

    @field_validator("effective_date", "decision_date")
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError("dates must use YYYY-MM-DD")
            date.fromisoformat(value)
        return value

    @model_validator(mode="after")
    def pages(self):
        if (self.page_start is None) != (self.page_end is None):
            raise ValueError("page_start and page_end must be supplied together")
        if self.page_start and self.page_end < self.page_start:
            raise ValueError("page_end precedes page_start")
        if self.kind == "rule" and (not self.section or self.page_start is None):
            raise ValueError("rule chunks require section and PDF pages")
        return self


class Evidence(Chunk):
    rank: int = Field(ge=1)
    score: float
    score_type: str


class ShapFactor(StrictModel):
    feature: str = Field(min_length=1)
    value: str | float | int | bool | None = None
    contribution: float
    scale: Literal["raw_margin"] = "raw_margin"
    source: str = "catboost_local_shap"


class Prediction(StrictModel):
    commission_probability: float = Field(ge=0, le=1)
    predicted_pathway: Literal["STAFF", "COMMISSION_RISK"]
    threshold: float = Field(ge=0, le=1)
    operating_mode: str = Field(min_length=1)
    operating_mode_definition: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    feature_schema_version: str = Field(min_length=1)
    model_status: str = Field(min_length=1)
    shap_factors: list[ShapFactor] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def consistent_threshold(self):
        expected = "COMMISSION_RISK" if self.commission_probability >= self.threshold else "STAFF"
        if self.predicted_pathway != expected:
            raise ValueError("predicted_pathway disagrees with the supplied producer threshold")
        return self


class QueryRequest(StrictModel):
    query: str = Field(min_length=1, max_length=4000)
    property_context: dict[str, Any] = Field(default_factory=dict)
    prediction: Prediction | None = None
    top_k_rules: int = Field(default=5, ge=1, le=10)
    top_k_permits: int = Field(default=3, ge=0, le=10)

    @field_validator("property_context")
    @classmethod
    def bounded_context(cls, value):
        import json
        if len(json.dumps(value, allow_nan=False)) > 12000:
            raise ValueError("property_context is limited to 12000 JSON characters")
        return value


class Claim(StrictModel):
    text: str = Field(min_length=1, max_length=3000)
    citations: list[str] = Field(min_length=1, max_length=20)
    kind: Literal["rule", "precedent", "interpretation"]


class Answer(StrictModel):
    status: Literal["evidence_summary", "needs_information", "insufficient_context"]
    claims: list[Claim] = Field(default_factory=list, max_length=20)
    recommendations: list[Claim] = Field(default_factory=list, max_length=15)
    missing_information: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=20)
