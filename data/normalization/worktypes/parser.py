"""Split only demonstrably recognized clauses, protecting complete aliases."""

import re

from .configuration import load_configuration
from .mapper import map_phrase

SEPARATOR = re.compile(r",\s*|;\s*|\s+AND\s+")


def parse_worktypes(text: str) -> tuple[list[str], bool]:
    """Split recognized work clauses and flag uncertain splits."""
    taxonomy, _ = load_configuration()
    aliases = taxonomy["exact_aliases"]
    if text in aliases:
        return [text], False
    protected = []
    for alias in sorted(aliases, key=lambda value: (-len(value), value)):
        for match in re.finditer(re.escape(alias), text):
            start, end = match.span()
            if (start and text[start - 1].isalnum()) or (end < len(text) and text[end].isalnum()):
                continue
            if not any(start < previous_end and end > previous_start for previous_start, previous_end in protected):
                protected.append((start, end))
    boundaries, depth = [], 0
    for match in SEPARATOR.finditer(text):
        depth = text[: match.start()].count("(") - text[: match.start()].count(")")
        if depth == 0 and not any(start <= match.start() < end for start, end in protected):
            boundaries.append(match.span())
    if not boundaries:
        return [text], False
    phrases, cursor = [], 0
    for start, end in boundaries:
        phrases.append(text[cursor:start].strip())
        cursor = end
    phrases.append(text[cursor:].strip())
    if all(phrase and "UNKNOWN" not in map_phrase(phrase).canonical_categories for phrase in phrases):
        return phrases, False
    return [text], True
