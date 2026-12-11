"""Require 70% line coverage independently for each active data-science scope."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


SCOPES = {
    "ingestion": ("data/ingestion/", "data/ingestion/socrata_client.py"),
    "preparation": ("data/preparation/", "data/preparation/transforms.py"),
    "modeling": ("modeling/", "modeling/train_pathway_model.py"),
    "ml_workflow": ("ml-workflow/", "ml-workflow/component_runner.py"),
}


def summarize(coverage: dict, minimum: float = 70) -> dict:
    """Count source lines by scope, rejecting absent files or weak coverage."""
    files = coverage.get("files", {})
    results = {}
    for name, (prefix, required) in SCOPES.items():
        scoped = {path: value for path, value in files.items() if path.startswith(prefix) and "/tests/" not in path}
        if required not in scoped:
            raise ValueError(f"Coverage report is missing required source file: {required}")
        covered = sum(value["summary"]["covered_lines"] for value in scoped.values())
        missed = sum(value["summary"]["missing_lines"] for value in scoped.values())
        if not covered + missed:
            raise ValueError(f"Coverage report contains no executable lines for {name}")
        exact_percent = 100 * covered / (covered + missed)
        percent = round(exact_percent, 2)
        gaps = sorted(
            (
                {"file": path, "function": function, "missed_lines": details["summary"]["missing_lines"]}
                for path, value in scoped.items()
                for function, details in value.get("functions", {}).items()
                if function and details["summary"]["missing_lines"] > 0
            ),
            key=lambda item: item["missed_lines"],
            reverse=True,
        )
        results[name] = {
            "covered_lines": covered,
            "missed_lines": missed,
            "line_coverage_percent": percent,
            "largest_missed_functions": gaps[:5],
            "passes": exact_percent >= minimum,
        }
    return {
        "minimum_line_coverage_percent": minimum,
        "scopes": results,
        "passes": all(item["passes"] for item in results.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum", type=float, default=70)
    args = parser.parse_args()
    result = summarize(json.loads(args.coverage.read_text()), args.minimum)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for name, values in result["scopes"].items():
        print(
            f"{name}: {values['covered_lines']} covered, {values['missed_lines']} missed, "
            f"{values['line_coverage_percent']}%"
        )
    if not result["passes"]:
        raise SystemExit("Pipeline line coverage is below the required minimum")


if __name__ == "__main__":
    main()
