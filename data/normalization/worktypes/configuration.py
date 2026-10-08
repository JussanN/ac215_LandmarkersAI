"""Load the work-type labels and modifier rules once per process."""

import json
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).parent


@lru_cache(maxsize=1)
def load_configuration() -> tuple[dict, dict]:
    """Load the matching taxonomy and modifier rules."""
    taxonomy = json.loads((PACKAGE_DIR / "taxonomy.json").read_text())
    modifiers = json.loads((PACKAGE_DIR / "modifiers.json").read_text())
    if taxonomy["version"] != modifiers["version"]:
        raise ValueError("Taxonomy and modifier versions must match")
    return taxonomy, modifiers
