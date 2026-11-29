"""Simple eligibility and time splits for the first review-path model."""

from dataclasses import dataclass
from datetime import date

from data.normalization.review_types import load_review_mapping

from .config import load_config

PERMIT_DECISIONS = {entry.source_value for entry in load_review_mapping().entries if entry.category == "PERMIT"}


@dataclass(frozen=True)
class SplitDates:
    train_start: date
    validation_start: date
    test_start: date
    test_end: date

    def __post_init__(self) -> None:
        """Require chronological, nonoverlapping modeling splits."""
        if not self.train_start < self.validation_start < self.test_start < self.test_end:
            raise ValueError("Split dates must satisfy train < validation < test < test end")


def default_split_dates() -> SplitDates:
    """Read the default modeling split boundaries."""
    config = load_config()
    return SplitDates(
        train_start=config.modeling_start,
        validation_start=config.validation_start,
        test_start=config.test_start,
        test_end=config.test_end,
    )


def cohort(received: date, splits: SplitDates) -> tuple[str, date | None]:
    """Find the modeling split and its decision-date cutoff."""
    if received < splits.train_start:
        return "EXCLUDED", None
    if received < splits.validation_start:
        return "TRAIN", splits.validation_start
    if received < splits.test_start:
        return "VALIDATION", splits.test_start
    if received < splits.test_end:
        return "TEST", splits.test_end
    return "EXCLUDED", None


def eligibility(
    record: dict,
    repeated_dockets: set[str],
    splits: SplitDates,
) -> tuple[str, str]:
    """Return cohort and a blank reason when an application is eligible."""
    received_text = record.get("received_date_parsed")
    received = date.fromisoformat(received_text) if received_text else None
    if received is None:
        return "EXCLUDED", "INVALID_RECEIVED_DATE"
    split, cutoff = cohort(received, splits)
    if cutoff is None:
        reason = "BEFORE_TRAIN_START" if received < splits.train_start else "AFTER_TEST_END"
        return "EXCLUDED", reason
    docket = record.get("docket")
    if not docket:
        return "EXCLUDED", "MISSING_DOCKET"
    if docket in repeated_dockets:
        return "EXCLUDED", "REPEATED_DOCKET"
    if record.get("review_type") not in {"STAFF", "COMMISSION"}:
        return "EXCLUDED", "NO_APPROVED_REVIEW_LABEL"
    if record.get("regulation_type") not in PERMIT_DECISIONS:
        return "EXCLUDED", "NOT_A_PERMIT_DECISION"
    issued_text = record.get("issue_date_parsed")
    if not issued_text:
        return "EXCLUDED", "MISSING_DECISION_DATE"
    issued = date.fromisoformat(issued_text)
    if issued < received:
        return "EXCLUDED", "DECISION_BEFORE_RECEIPT"
    if issued >= cutoff:
        # A decision after the next period began was not knowable at this split.
        return "EXCLUDED", "DECISION_AFTER_SPLIT_CUTOFF"
    if not record.get("assigned_labels"):
        return "EXCLUDED", "NO_PHYSICAL_WORK_LABEL"
    if record.get("borough_status") != "VALID" or record.get("block_status") != "VALID":
        return "EXCLUDED", "INVALID_BOROUGH_OR_BLOCK"
    return split, ""
