"""Pure orchestration for one review-pathway model-training execution.

This module deliberately knows nothing about CLIs, paths, W&B, DVC, or cloud
clients. Callers supply the model-specific operations and decide how to persist
the returned result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd
import numpy as np


@dataclass(frozen=True)
class TrainingOperations:
    """Pure model operations supplied by the review-pathway implementation."""

    train_logistic: Callable[..., Any]
    train_catboost: Callable[..., Any]
    calibrate_candidate: Callable[..., list[dict]]
    choose_operating_modes: Callable[..., dict]
    model_comparison: Callable[..., pd.DataFrame]
    choose_production_candidate: Callable[..., Any]
    threshold_table: Callable[..., pd.DataFrame]
    borough_robustness: Callable[..., pd.DataFrame]
    geographic_robustness: Callable[..., pd.DataFrame]
    worktype_robustness: Callable[..., pd.DataFrame]
    regulatory_change_analysis: Callable[..., pd.DataFrame]
    unknown_worktype_diagnostics: Callable[..., pd.DataFrame]


@dataclass(frozen=True)
class TrainingResult:
    """The complete in-memory result of fitting and evaluating candidates."""

    candidates: list[Any]
    selected: Any
    calibration: pd.DataFrame
    comparison: pd.DataFrame
    thresholds: pd.DataFrame
    threshold_document: dict
    diagnostics: dict[str, pd.DataFrame]


def run_training(
    *,
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    config: dict,
    full_transformer: Any,
    compact_transformer: Any,
    operations: TrainingOperations,
) -> TrainingResult:
    """Fit candidates and return evaluations without writing or tracking anything."""
    logistic = operations.train_logistic(data, target, full_transformer, config)
    full = operations.train_catboost(
        "catboost_full",
        "full",
        data,
        target,
        full_transformer,
        config,
    )
    compact = operations.train_catboost(
        "catboost_compact",
        "compact",
        data,
        target,
        compact_transformer,
        config,
    )
    candidates = [logistic, full, compact]

    calibration_rows = []
    for candidate in candidates:
        calibration_rows.extend(operations.calibrate_candidate(candidate, target, config))
        operations.choose_operating_modes(candidate, target, config)
    calibration = pd.DataFrame(calibration_rows)

    comparison = operations.model_comparison(candidates, target, config)
    selected = operations.choose_production_candidate(candidates, comparison, config)

    threshold_options = selected.operating_modes
    grid_settings = config["threshold_grid"]
    thresholds = operations.threshold_table(
        target["validation"],
        selected.validation_probability,
        np.linspace(
            grid_settings["minimum"],
            grid_settings["maximum"],
            grid_settings["steps"],
        ),
        [values["threshold"] for values in threshold_options.values()],
    )
    threshold_document = {
        "default_mode": config["default_operating_mode"],
        "selection_split": "validation",
        "operating_modes": threshold_options,
    }
    default_threshold = threshold_options[config["default_operating_mode"]]["threshold"]
    probability = {
        "validation": selected.validation_probability,
        "development_test": selected.test_probability,
    }
    diagnostics = {
        "borough_robustness": operations.borough_robustness(
            data,
            target,
            probability,
            default_threshold,
            config,
        ),
        "geographic_robustness": operations.geographic_robustness(
            data,
            target,
            probability,
            default_threshold,
            config,
        ),
        "worktype_robustness": operations.worktype_robustness(
            data,
            target,
            probability,
            default_threshold,
            full_transformer,
            config,
        ),
        "unknown_worktype_diagnostics": operations.unknown_worktype_diagnostics(
            data,
            target,
            probability,
            full_transformer,
        ),
    }
    if config.get("regulatory_change_date"):
        diagnostics["regulatory_change_analysis"] = operations.regulatory_change_analysis(
            data,
            target,
            probability,
            default_threshold,
            config,
        )
    return TrainingResult(
        candidates=candidates,
        selected=selected,
        calibration=calibration,
        comparison=comparison,
        thresholds=thresholds,
        threshold_document=threshold_document,
        diagnostics=diagnostics,
    )
