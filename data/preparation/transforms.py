"""Readable derived columns; source columns are always retained."""

from datetime import date
from functools import lru_cache

from data.normalization.dates import normalize_date
from data.normalization.designations import normalize_permit_designations
from data.normalization.identifiers import normalize_identifiers
from data.normalization.review_types import normalize_review_type
from data.normalization.worktypes import normalize_worktypes

from .config import load_config, normalization_cohort

CONFIG = load_config()


def add_derived(record: dict, derived: dict) -> dict:
    """Append normalized columns without overwriting source columns."""
    if set(record) & set(derived):
        raise ValueError("Derived columns must not overwrite source columns")
    return {**record, **derived}


def identifier_columns(record: dict) -> dict:
    """Create normalized borough, block, lot, and BBL columns."""
    result = normalize_identifiers(record.get("borough"), record.get("block"),
                                   record.get("lot"), record.get("bbl"))
    columns = {"borough_normalized": result.borough, "block_normalized": result.block,
               "lot_normalized": result.lot, "borough_block": result.borough_block,
               "borough_status": result.borough_status, "block_status": result.block_status,
               "lot_status": result.lot_status}
    if "bbl" in record:
        columns["bbl_normalized"] = result.bbl
    return columns


def designation_columns(result) -> dict:
    """Flatten parsed designations into readable CSV columns."""
    columns = {"designation_types": "; ".join(result.designation_types),
               "designation_names": "; ".join(result.designation_names),
               "designation_parse_status": result.designation_parse_status,
               "designation_unlabeled_text": "; ".join(result.unrecognized_segments)}
    for kind in ("INDIVIDUAL_LANDMARK", "HISTORIC_DISTRICT", "INTERIOR_LANDMARK", "SCENIC_LANDMARK"):
        columns[f"is_{kind.lower()}"] = getattr(result, f"is_{kind.lower()}")
        columns[f"{kind.lower()}_names"] = "; ".join(result.names_by_type.get(kind, []))
    return columns


@lru_cache(maxsize=8192)
def permit_designation_columns(value: str | None) -> dict:
    """Parse a permit designation into prepared CSV columns."""
    return designation_columns(normalize_permit_designations(value))


@lru_cache(maxsize=8192)
def work_columns(value: str | None) -> dict:
    """Parse work text into readable labels and review columns."""
    result = normalize_worktypes(value)
    # Lists use semicolon-separated cells so they can be read directly in a table.
    columns = {
        "worktypes_normalized": result.worktypes_normalized,
        "assigned_labels": "; ".join(kind for kind in result.canonical_categories if kind != "UNKNOWN"),
        "unlabeled_text": "; ".join(dict.fromkeys(
            phrase.unknown_content for phrase in result.phrases if phrase.unknown_content)),
        "worktypes_missing": result.worktypes_normalized is None,
        "administrative_items": "; ".join(result.administrative_flags),
        "worktype_ambiguous": result.ambiguous,
        "worktype_modifier_conflicts": "; ".join(result.modifier_conflicts),
    }
    columns.update({f"worktype_{family}": "; ".join(values)
                    for family, values in result.modifiers.items()})
    # This readable detail preserves which qualifiers belong to which work phrase.
    # Model features use normalize_worktypes(original text), not this display column.
    details = []
    for phrase in result.phrases:
        labels = ", ".join(kind for kind in phrase.canonical_categories if kind != "UNKNOWN")
        qualifiers = "; ".join(f"{family}: {', '.join(values)}"
                               for family, values in phrase.modifiers.items() if values)
        if labels and qualifiers:
            note = "; scope unclear" if phrase.modifier_scope_ambiguous else ""
            details.append(f"{labels} [{qualifiers}{note}]")
    columns["worktype_details"] = "; ".join(details)
    return columns


@lru_cache(maxsize=32768)
def date_columns(value: str | None) -> dict:
    """Return a parsed date and its validity status."""
    result = normalize_date(value)
    return {"parsed_date": result.parsed_date.isoformat() if result.parsed_date else None,
            "parse_status": result.parse_status}


@lru_cache(maxsize=64)
def review_columns(value: str | None) -> dict:
    """Return the proposed, approved, and mapping-status review fields."""
    result = normalize_review_type(value)
    return {"proposed_review_type": result.proposed_review_type,
            "review_type": result.review_type,
            "review_type_mapping_status": result.review_type_mapping_status}


def prepared_permit(record: dict) -> dict:
    """Keep a source permit row and append all derived fields."""
    derived = {**identifier_columns(record), **permit_designation_columns(record.get("lmnametype")),
               **work_columns(record.get("worktypes")), **review_columns(record.get("regulation_type"))}
    for field in ("received_date", "issue_date", "expiration_date"):
        parsed = date_columns(record.get(field))
        derived[f"{field}_parsed"] = parsed["parsed_date"]
        derived[f"{field}_parse_status"] = parsed["parse_status"]
    received_text = derived["received_date_parsed"]
    received = date.fromisoformat(received_text) if received_text else None
    derived["normalization_cohort"] = normalization_cohort(received, CONFIG)
    return add_derived(record, derived)
