"""Stable scalar features; administrative flags and their counts are opt-in."""

from .configuration import load_configuration
from .models import NormalizedWorktypes
from .normalizer import normalize_worktypes

COUNT_FEATURES = {
    "work_category_count",
    "atomic_worktype_count",
    "modifier_count",
    "unknown_worktype_count",
}


def to_prediction_features(
    result: NormalizedWorktypes,
    *,
    include_administrative: bool = False,
) -> dict[str, int]:
    """Turn normalized work phrases into numeric prediction indicators."""
    taxonomy, config = load_configuration()
    if result.worktype_taxonomy_version != taxonomy["version"]:
        raise ValueError("Work-type result does not match the current feature schema version")
    physical = [phrase for phrase in result.phrases if not phrase.administrative_only]
    features = {f"work_{kind.lower()}": int(kind in result.canonical_categories) for kind in taxonomy["categories"]}
    for family, definition in config["families"].items():
        values = {value for phrase in physical for value in phrase.modifiers[family]}
        features[f"{family}_known"] = int(bool(values))
        features[f"{family}_conflict"] = int(any(family in phrase.modifier_conflicts for phrase in physical))
        for value in definition["values"]:
            features[f"{family}_{value.lower()}"] = int(value in values)
        # Keep protected associations distinct, e.g. visible signage vs non-visible HVAC.
        if family in config["scoped_feature_families"]:
            for kind in taxonomy["categories"]:
                if kind == "UNKNOWN":
                    continue
                scoped = {
                    value
                    for phrase in physical
                    if kind in phrase.canonical_categories and not phrase.modifier_scope_ambiguous
                    for value in phrase.modifiers[family]
                }
                for value in definition["values"]:
                    features[f"work_{kind.lower()}__{family}_{value.lower()}"] = int(value in scoped)
    features.update(
        work_category_count=len(set(result.canonical_categories) - {"UNKNOWN"}),
        atomic_worktype_count=len(physical),
        modifier_count=sum(len(values) for phrase in physical for values in phrase.modifiers.values()),
        unknown_worktype_present=int("UNKNOWN" in result.canonical_categories),
        unknown_worktype_count=len(result.unknown_phrases),
        worktypes_missing=int(result.worktypes_normalized is None),
        modifier_scope_ambiguous=int(any(phrase.modifier_scope_ambiguous for phrase in physical)),
        work_mapping_ambiguous=int(any(phrase.ambiguous for phrase in physical)),
    )
    if include_administrative:
        flags = sorted({rule["flag"] for rule in taxonomy["administrative_rules"]})
        features.update({f"administrative_{flag.lower()}": int(flag in result.administrative_flags) for flag in flags})
        features["administrative_worktype_present"] = int(bool(result.administrative_flags))
        features["administrative_worktype_count"] = sum(bool(phrase.administrative_flags) for phrase in result.phrases)
    return features


def work_feature_tokens(value: str | None) -> str:
    """Convert work text into the compact feature value used by the model."""
    features = to_prediction_features(normalize_worktypes(value))
    tokens = [name for name, enabled in features.items() if name not in COUNT_FEATURES and enabled == 1]
    return "; ".join(tokens)
