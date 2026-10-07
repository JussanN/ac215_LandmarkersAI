"""Independent modeling/retrieval windows and a fixed normalization holdout."""

from datetime import date
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, model_validator

from data.normalization.dates import normalize_date

REPO_ROOT = Path(__file__).resolve().parents[2]
REVIEW_DIR = REPO_ROOT / "data/datasets/prepared/review"
ABSOLUTE_MODELING_FLOOR = date(1994, 1, 1)
Cohort = Literal["DEVELOPMENT", "NORMALIZATION_HOLDOUT", "BEFORE_DEVELOPMENT", "AFTER_HOLDOUT", "INVALID_DATE"]


class PreparationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    modeling_start: date
    retrieval_start: date
    retrieval_end: date | None = None
    normalization_development_start: date
    normalization_holdout_start: date
    normalization_holdout_end: date

    @model_validator(mode="after")
    def valid_windows(self):
        if self.modeling_start < ABSOLUTE_MODELING_FLOOR:
            raise ValueError("Modeling cannot include dates before 1994-01-01")
        if not ABSOLUTE_MODELING_FLOOR <= self.normalization_development_start < self.normalization_holdout_start < self.normalization_holdout_end:
            raise ValueError("Normalization windows must be chronological and disjoint")
        start, end = self.normalization_holdout_start, self.normalization_holdout_end
        if (start.month, start.day, end.month, end.day) != (1, 1, 1, 1) or end.year != start.year + 1:
            raise ValueError("Normalization holdout must cover one complete calendar year")
        if self.retrieval_end is not None and self.retrieval_end <= self.retrieval_start:
            raise ValueError("Retrieval end must be after retrieval start")
        return self


def load_config() -> PreparationConfig:
    return PreparationConfig.model_validate_json(Path(__file__).with_name("config.json").read_text())


def normalization_cohort(value: date | None, config: PreparationConfig) -> Cohort:
    if value is None:
        return "INVALID_DATE"
    if value < config.normalization_development_start:
        return "BEFORE_DEVELOPMENT"
    if value < config.normalization_holdout_start:
        return "DEVELOPMENT"
    if value < config.normalization_holdout_end:
        return "NORMALIZATION_HOLDOUT"
    return "AFTER_HOLDOUT"


def select_normalization_development(
    permits: pd.DataFrame, config: PreparationConfig | None = None,
) -> pd.DataFrame:
    """Phase 3 must seed work-type rules only from this earlier-date subset."""
    config = load_config() if config is None else config
    cohorts = {
        value: normalization_cohort(normalize_date(value).parsed_date, config)
        for value in permits["received_date"].unique()
    }
    return permits.loc[permits["received_date"].map(cohorts).eq("DEVELOPMENT")].copy()
