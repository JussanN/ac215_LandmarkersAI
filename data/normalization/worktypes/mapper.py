"""Exact aliases first; bounded rules retain unexplained text as UNKNOWN."""

import re

from .configuration import load_configuration
from .models import WorkPhrase
from .modifiers import extract_modifiers


def _mask(text: str, spans: list[tuple[int, int]]) -> str:
    """Replace matched text spans with spaces for residual-word checks."""
    characters = list(text)
    for start, end in spans:
        characters[start:end] = " " * (end - start)
    return "".join(characters)


def map_phrase(text: str) -> WorkPhrase:
    """Map one work phrase while preserving words the rules cannot explain."""
    taxonomy, _ = load_configuration()
    flags, admin_spans, admin_only = set(), [], False
    for rule in taxonomy["administrative_rules"]:
        for match in re.finditer(rule["pattern"], text):
            flags.add(rule["flag"])
            admin_spans.append(match.span())
            admin_only |= rule.get("administrative_only", False)
    physical_text = _mask(text, admin_spans)
    modifiers, conflicts, modifier_spans = extract_modifiers(text)
    categories, category_spans = set(), []
    matched_categories = []
    category_conflict = False
    alias = taxonomy["exact_aliases"].get(text)
    unknown = None
    if alias is not None:
        categories.update(alias)
        if "UNKNOWN" in categories:
            unknown = text
    elif admin_only:
        # A paperwork-only phrase must not become physical work via a shared word.
        categories = set()
    else:
        for rule in taxonomy["category_rules"]:
            matches = list(re.finditer(rule["pattern"], physical_text))
            if matches:
                for match in matches:
                    start, end = match.span()
                    category_conflict |= any(
                        start < previous_end and end > previous_start and rule["category"] != kind
                        for previous_start, previous_end, kind in matched_categories
                    )
                    matched_categories.append((start, end, rule["category"]))
                categories.add(rule["category"])
                category_spans.extend(match.span() for match in matches)
        residual = _mask(physical_text, category_spans + modifier_spans)
        # Only explicit connecting grammar is ignored for coverage; original text is retained.
        residual = re.sub(taxonomy["coverage_connectors"], " ", residual)
        residual = re.sub(r"[^\w]+", " ", residual).strip()
        if residual or not categories and not flags:
            unknown = residual or text
            categories.add("UNKNOWN")
    physical_categories = categories - {"UNKNOWN"}
    scope_ambiguous = category_conflict or len(physical_categories) > 1 and any(modifiers.values())
    return WorkPhrase(
        source_phrase=text,
        canonical_categories=sorted(categories),
        modifiers=modifiers,
        modifier_conflicts=conflicts,
        modifier_scope_ambiguous=scope_ambiguous,
        administrative_flags=sorted(flags),
        administrative_only=not categories and bool(flags),
        unknown_content=unknown,
        ambiguous=bool(conflicts) or scope_ambiguous,
    )
