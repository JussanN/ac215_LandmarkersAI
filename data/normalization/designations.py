"""Extract explicit permit types and aggregate the existing LPC building fields."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Literal, Mapping

from pydantic import BaseModel, Field

DesignationType = Literal[
    "INDIVIDUAL_LANDMARK",
    "HISTORIC_DISTRICT",
    "INTERIOR_LANDMARK",
    "SCENIC_LANDMARK",
]
FLAG_TYPES = {
    "is_individual_landmark": "INDIVIDUAL_LANDMARK",
    "is_historic_district": "HISTORIC_DISTRICT",
    "is_interior_landmark": "INTERIOR_LANDMARK",
    "is_scenic_landmark": "SCENIC_LANDMARK",
}
# Commas inside property names remain intact; only colon-delimited labels end a segment.
TYPE_MARKER = re.compile(r":\s*([^:,]*?)(?=\s*(?:,|$))")


class Designations(BaseModel):
    designation_types: list[DesignationType] = Field(default_factory=list)
    designation_names: list[str] = Field(default_factory=list)
    names_by_type: dict[DesignationType, list[str]] = Field(default_factory=dict)
    is_individual_landmark: bool | None = None
    is_historic_district: bool | None = None
    is_interior_landmark: bool | None = None
    is_scenic_landmark: bool | None = None
    designation_parse_status: Literal[
        "PARSED",
        "CORRECTED",
        "PARTIAL",
        "UNRECOGNIZED",
        "MISSING",
        "NO_DESIGNATION",
    ]
    designation_mapping_version: str
    unrecognized_segments: list[str] = Field(default_factory=list)
    corrections_applied: list[str] = Field(default_factory=list)
    source_record_count: int


@lru_cache(maxsize=1)
def designation_config() -> dict:
    """Load the reviewed designation labels and corrections."""
    return json.loads(Path(__file__).with_name("designation_mapping.json").read_text())


def _result(names, status, unknown, corrections, count, *, interior_supported=True):
    """Build designation names and flags from the parsed source records."""
    complete = status in {"PARSED", "CORRECTED", "NO_DESIGNATION"}
    flags = {}
    for field, kind in FLAG_TYPES.items():
        flags[field] = None
        if kind in names:
            flags[field] = True
        elif complete:
            flags[field] = False
    if not interior_supported:
        flags["is_interior_landmark"] = None
    unique = {kind: sorted(set(values)) for kind, values in sorted(names.items())}
    return Designations(
        designation_types=list(unique),
        designation_names=sorted({name for values in unique.values() for name in values}),
        names_by_type=unique,
        **flags,
        designation_parse_status=status,
        designation_mapping_version=designation_config()["version"],
        unrecognized_segments=sorted(set(unknown)),
        corrections_applied=sorted(set(corrections)),
        source_record_count=count,
    )


def normalize_permit_designations(value: str | None) -> Designations:
    """Split each 'name: type' segment, retaining any segment we cannot map."""
    if value is None or not value.strip():
        return _result({}, "MISSING", [], [], 1)
    config = designation_config()
    labels = {label.casefold(): kind for label, kind in config["type_labels"].items()}
    corrections = {
        entry["source_label"].casefold(): entry["proposed_type"]
        for entry in config["audited_corrections"]
        if entry["status"] == "approved"
    }
    names, unknown, applied = {}, [], []
    cursor = 0
    for match in TYPE_MARKER.finditer(value):
        name = value[cursor : match.start()].strip(" ,")
        label = match.group(1).strip()
        kind = labels.get(label.casefold())
        if kind is None and label.casefold() in corrections:
            kind = corrections[label.casefold()]
            applied.append(label)
        if kind:
            names.setdefault(kind, [])
            if name:
                names[kind].append(name)
            else:
                unknown.append(value[cursor : match.end()])
        else:
            unknown.append(value[cursor : match.end()].strip(" ,"))
        cursor = match.end()
    remainder = value[cursor:].strip(" ,")
    if remainder:
        unknown.append(remainder)
    if unknown:
        status = "PARTIAL" if names else "UNRECOGNIZED"
    else:
        status = "CORRECTED" if applied else "PARSED"
    return _result(names, status, unknown, applied, 1)


def _building_name(value: object) -> str | None:
    """Return a usable building name, ignoring blanks and zero placeholders."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text != "0" else None


def normalize_building_designations(records: Iterable[Mapping[str, object]]) -> Designations:
    """Aggregate every supplied row; absent interior evidence is always unknown."""
    names, unknown, count = {}, [], 0
    for record in records:
        count += 1
        for field in ("lm_orig", "lm_new", "hist_dist"):
            if record.get(field) is None or str(record[field]).strip() == "":
                unknown.append(f"record {count}: missing {field}")
        landmark_names = {_building_name(record.get(field)) for field in ("lm_orig", "lm_new")} - {None}
        district = _building_name(record.get("hist_dist"))
        label = district.casefold() if district else None
        if label == "scenic landmark":
            names.setdefault("SCENIC_LANDMARK", []).extend(landmark_names)
            continue
        if landmark_names or label == "individual landmark":
            names.setdefault("INDIVIDUAL_LANDMARK", []).extend(landmark_names)
        if label == "interior landmark":
            # This field has no interior labels in the audited source snapshot.
            unknown.append(f"record {count}: unsupported interior label")
        elif district and label != "individual landmark":
            names.setdefault("HISTORIC_DISTRICT", []).append(district)
    if not count or unknown and not names:
        status = "MISSING"
    elif unknown:
        status = "PARTIAL"
    else:
        status = "PARSED" if names else "NO_DESIGNATION"
    return _result(names, status, unknown, [], count, interior_supported=False)
