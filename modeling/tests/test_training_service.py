"""Tests for the side-effect-free training orchestration service."""

from types import SimpleNamespace

import numpy as np
import pandas as pd

from modeling.training import TrainingOperations, run_training


def candidate(name: str) -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        operating_modes=None,
        validation_probability=np.array([0.2]),
        test_probability=np.array([0.3]),
    )


def test_service_returns_training_results_without_persisting_or_tracking():
    calls: list[str] = []

    def logistic(*_args):
        calls.append("logistic")
        return candidate("logistic_baseline")

    def catboost(name, *_args):
        calls.append(name)
        return candidate(name)

    def calibrate(item, *_args):
        calls.append(f"calibrate:{item.name}")
        return [{"model": item.name, "split": "validation"}]

    def choose_modes(item, *_args):
        item.operating_modes = {
            "BALANCED": {"threshold": 0.2},
        }
        return item.operating_modes

    def comparison(items, *_args):
        return pd.DataFrame({"model": [item.name for item in items]})

    def selected(items, *_args):
        return next(item for item in items if item.name == "catboost_compact")

    def frame(*_args):
        return pd.DataFrame({"value": [1]})

    operations = TrainingOperations(
        train_logistic=logistic,
        train_catboost=catboost,
        calibrate_candidate=calibrate,
        choose_operating_modes=choose_modes,
        model_comparison=comparison,
        choose_production_candidate=selected,
        threshold_table=frame,
        borough_robustness=frame,
        geographic_robustness=frame,
        worktype_robustness=frame,
        regulatory_change_analysis=frame,
        unknown_worktype_diagnostics=frame,
    )
    data = {
        name: pd.DataFrame({"value": [1]})
        for name in (
            "train",
            "validation",
            "development_test",
        )
    }
    target = {name: pd.Series([0]) for name in data}
    config = {
        "threshold_grid": {"minimum": 0.0, "maximum": 1.0, "steps": 3},
        "default_operating_mode": "BALANCED",
        "regulatory_change_date": None,
    }

    result = run_training(
        data=data,
        target=target,
        config=config,
        full_transformer=object(),
        compact_transformer=object(),
        operations=operations,
    )

    assert [item.name for item in result.candidates] == [
        "logistic_baseline",
        "catboost_full",
        "catboost_compact",
    ]
    assert result.selected.name == "catboost_compact"
    assert result.calibration["model"].tolist() == [
        "logistic_baseline",
        "catboost_full",
        "catboost_compact",
    ]
    assert set(result.diagnostics) == {
        "borough_robustness",
        "geographic_robustness",
        "worktype_robustness",
        "unknown_worktype_diagnostics",
    }
    assert calls == [
        "logistic",
        "catboost_full",
        "catboost_compact",
        "calibrate:logistic_baseline",
        "calibrate:catboost_full",
        "calibrate:catboost_compact",
    ]
