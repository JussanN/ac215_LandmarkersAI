"""Default modeling split dates and the fixed normalization holdout."""

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
ABSOLUTE_MODELING_FLOOR = date(1994, 1, 1)
Cohort = Literal["DEVELOPMENT", "NORMALIZATION_HOLDOUT", "BEFORE_DEVELOPMENT", "AFTER_HOLDOUT", "INVALID_DATE"]


class PreparationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    modeling_start: date
    validation_start: date
    test_start: date
    test_end: date
    normalization_development_start: date
    normalization_holdout_start: date
    normalization_holdout_end: date

    @model_validator(mode="after")
    def valid_windows(self):
        """Check that modeling and normalization date windows are valid."""
        if self.modeling_start < ABSOLUTE_MODELING_FLOOR:
            raise ValueError("Modeling cannot include dates before 1994-01-01")
        if not self.modeling_start < self.validation_start < self.test_start < self.test_end:
            raise ValueError("Modeling split dates must be chronological and disjoint")
        if (
            not ABSOLUTE_MODELING_FLOOR
            <= self.normalization_development_start
            < self.normalization_holdout_start
            < self.normalization_holdout_end
        ):
            raise ValueError("Normalization windows must be chronological and disjoint")
        start, end = self.normalization_holdout_start, self.normalization_holdout_end
        if (start.month, start.day, end.month, end.day) != (1, 1, 1, 1) or end.year != start.year + 1:
            raise ValueError("Normalization holdout must cover one complete calendar year")
        return self


def load_config() -> PreparationConfig:
    """Load the preparation dates from the local JSON file."""
    return PreparationConfig.model_validate_json(Path(__file__).with_name("config.json").read_text())


def normalization_cohort(value: date | None, config: PreparationConfig) -> Cohort:
    """Assign a received date to the normalization review period."""
    if value is None:
        return "INVALID_DATE"
    if value < config.normalization_development_start:
        return "BEFORE_DEVELOPMENT"
    if value < config.normalization_holdout_start:
        return "DEVELOPMENT"
    if value < config.normalization_holdout_end:
        return "NORMALIZATION_HOLDOUT"
    return "AFTER_HOLDOUT"
