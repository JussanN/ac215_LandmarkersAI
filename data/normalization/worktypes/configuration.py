"""Load one frozen release; reject config/code changes without a new release."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).parent


@lru_cache(maxsize=1)
def load_configuration() -> tuple[dict, dict]:
    release = json.loads((PACKAGE_DIR / "release.json").read_text())
    for filename, expected in release["sha256"].items():
        actual = hashlib.sha256((PACKAGE_DIR / filename).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Work-type release changed: {filename}. Increment the version and record a new release before use.")
    taxonomy = json.loads((PACKAGE_DIR / "taxonomy.json").read_text())
    modifiers = json.loads((PACKAGE_DIR / "modifiers.json").read_text())
    if taxonomy["version"] != release["version"] or modifiers["version"] != release["version"]:
        raise ValueError("Taxonomy, modifiers, and release versions must match")
    return taxonomy, modifiers
