"""Structured work descriptions; unknown information stays explicit."""

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "ADDITION_NEW_CONSTRUCTION", "AWNING", "ACCESSIBILITY", "EXCAVATION_STRUCTURAL",
    "FIRE_ESCAPE", "FLOOD_PROTECTION", "HVAC", "INTERIOR", "LIGHTING",
    "FACADE_RESTORATION", "SECURITY", "SIDEWALK", "SIGNAGE", "SITEWORK", "SOLAR",
    "STOREFRONT", "TELECOMMUNICATIONS", "TEMPORARY_INSTALLATION", "WINDOWS_DOORS",
    "OTHER", "UNKNOWN",
]
ModifierFamily = Literal[
    "actions", "visibility", "facade_locations", "historic_status", "existing_status",
    "illumination_status", "underpinning_status", "occupiable_status", "duration_status",
]


class MappingProvenance(BaseModel):
    source_phrase: str
    canonical_category: Category | None
    mapping_method: Literal["EXACT", "RULE", "UNKNOWN"]
    rule_id: str | None = None


class WorkPhrase(BaseModel):
    source_phrase: str
    canonical_categories: list[Category]
    modifiers: dict[ModifierFamily, list[str]]
    modifier_conflicts: list[ModifierFamily] = Field(default_factory=list)
    modifier_scope_ambiguous: bool = False
    administrative_flags: list[str] = Field(default_factory=list)
    administrative_only: bool = False
    unknown_content: str | None = None
    ambiguous: bool = False
    mapping_provenance: list[MappingProvenance]


class NormalizedWorktypes(BaseModel):
    worktypes_raw: str | None
    worktypes_normalized: str | None
    atomic_worktypes: list[str]
    atomic_worktype_count: int
    phrases: list[WorkPhrase]
    canonical_categories: list[Category]
    modifiers: dict[ModifierFamily, list[str]]
    modifier_conflicts: list[ModifierFamily]
    administrative_flags: list[str]
    unknown_phrases: list[str]
    ambiguous: bool
    worktype_taxonomy_version: str
