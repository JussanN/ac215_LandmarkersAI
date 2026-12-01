"""Compose formatting, conservative parsing, category mapping, and modifiers."""

from .configuration import load_configuration
from .formatting import normalize_text
from .mapper import map_phrase
from .models import NormalizedWorktypes
from .parser import parse_worktypes


def normalize_worktypes(value: str | None) -> NormalizedWorktypes:
    """Parse work text into categories, modifiers, and review flags."""
    taxonomy, modifiers_config = load_configuration()
    text = normalize_text(value)
    atomic, parse_ambiguous = parse_worktypes(text) if text else ([], False)
    phrases = [map_phrase(phrase) for phrase in atomic]
    categories = sorted({kind for phrase in phrases for kind in phrase.canonical_categories})
    if text is None:
        categories = ["UNKNOWN"]
    summary = {
        family: sorted({value for phrase in phrases for value in phrase.modifiers[family]})
        for family in modifiers_config["families"]
    }
    return NormalizedWorktypes(
        worktypes_raw=value,
        worktypes_normalized=text,
        atomic_worktypes=atomic,
        atomic_worktype_count=len(atomic),
        phrases=phrases,
        canonical_categories=categories,
        modifiers=summary,
        modifier_conflicts=sorted({family for phrase in phrases for family in phrase.modifier_conflicts}),
        administrative_flags=sorted({flag for phrase in phrases for flag in phrase.administrative_flags}),
        unknown_phrases=[phrase.source_phrase for phrase in phrases if phrase.unknown_content is not None],
        ambiguous=parse_ambiguous or any(phrase.ambiguous for phrase in phrases),
        worktype_taxonomy_version=taxonomy["version"],
    )
