"""Quarterly temporal windows for the monthly retraining check."""

from datetime import date

from data.preparation.modeling_policy import SplitDates


INITIAL_TRAIN_END = date(2024, 1, 1)


def quarter_start(day: date) -> date:
    return date(day.year, ((day.month - 1) // 3) * 3 + 1, 1)


def previous_quarter(start: date) -> date:
    month = start.month - 3
    return date(start.year if month > 0 else start.year - 1, month if month > 0 else month + 12, 1)


def rolling_splits(as_of: date) -> SplitDates:
    """Train before the two most recently completed calendar quarters."""
    test_end = quarter_start(as_of)
    test_start = previous_quarter(test_end)
    validation_start = previous_quarter(test_start)
    return SplitDates(date(2019, 1, 1), validation_start, test_start, test_end)
