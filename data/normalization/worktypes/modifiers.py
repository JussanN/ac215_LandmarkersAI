"""Match negative expressions first, without hiding separate positive mentions."""

import re

from .configuration import load_configuration


def extract_modifiers(text: str) -> tuple[dict, list[str], list[tuple[int, int]]]:
    """Find modifier values, conflicts, and their positions in a phrase."""
    _, config = load_configuration()
    values, conflicts, all_spans = {}, [], []
    for family, definition in config["families"].items():
        spans, found = [], set()
        for rule in definition["rules"]:
            for match in re.finditer(rule["pattern"], text):
                start, end = match.span()
                if any(start < previous_end and end > previous_start for previous_start, previous_end in spans):
                    continue
                found.add(rule["value"])
                spans.append((start, end))
        values[family] = sorted(found)
        conflict = definition["exclusive"] and len(found) > 1
        conflict |= any(set(pair) <= found for pair in definition.get("conflict_pairs", []))
        if conflict:
            conflicts.append(family)
        all_spans.extend(spans)
    return values, sorted(conflicts), all_spans
