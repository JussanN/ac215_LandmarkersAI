"""Change formatting while keeping meaningful words and punctuation."""

import re


def normalize_text(value: str | None) -> str | None:
    """Standardize spacing, case, and punctuation in work text."""
    if value is None:
        return None
    text = value.translate(str.maketrans({"–": "-", "—": "-", "−": "-", "‑": "-"})).upper()
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*-\s*", "-", text)
    text = re.sub(r"\s*([,;:])\s*", r"\1 ", text).strip()
    return text or None
