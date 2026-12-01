"""Probability calibration and configurable operating thresholds."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold


def _logit(probability: np.ndarray) -> np.ndarray:
    """Convert clipped probabilities to log odds for sigmoid calibration."""
    probability = np.clip(np.asarray(probability), 1e-6, 1 - 1e-6)
    return np.log(probability / (1 - probability)).reshape(-1, 1)


@dataclass
class ProbabilityCalibrator:
    """Small serializable wrapper for raw, sigmoid, or isotonic calibration."""

    method: str
    model: object | None = None
    fit_split: str | None = None

    def fit(
        self,
        probability: np.ndarray,
        target: pd.Series | np.ndarray,
        *,
        source_split: str,
    ) -> "ProbabilityCalibrator":
        """Fit the chosen calibration method using validation data only."""
        if source_split != "validation":
            raise ValueError("Calibration may only be fit on the validation period")
        probability = np.asarray(probability)
        target = np.asarray(target)
        if self.method == "raw":
            self.model = None
        elif self.method == "sigmoid":
            self.model = LogisticRegression(C=1_000_000, l1_ratio=0.0, max_iter=1000)
            self.model.fit(_logit(probability), target)
        elif self.method == "isotonic":
            self.model = IsotonicRegression(out_of_bounds="clip")
            self.model.fit(probability, target)
        else:
            raise ValueError(f"Unsupported calibration method: {self.method}")
        self.fit_split = source_split
        return self

    def predict(self, probability: np.ndarray) -> np.ndarray:
        """Apply the fitted calibration to raw model probabilities."""
        probability = np.asarray(probability)
        if self.fit_split != "validation":
            raise ValueError("Calibrator has not been fit on validation data")
        if self.method == "raw":
            return probability
        if self.method == "sigmoid":
            return self.model.predict_proba(_logit(probability))[:, 1]
        return self.model.predict(probability)


def expected_calibration_error(
    target: pd.Series | np.ndarray,
    probability: np.ndarray,
    bins: int = 10,
) -> float:
    """Calculate ECE with equal-frequency bins, which suits the rare target."""
    frame = pd.DataFrame({"target": np.asarray(target), "probability": probability})
    unique = frame["probability"].nunique()
    if unique < 2:
        return float(abs(frame["target"].mean() - frame["probability"].mean()))
    frame["bin"] = pd.qcut(
        frame["probability"],
        q=min(bins, unique),
        duplicates="drop",
    )
    grouped = frame.groupby("bin", observed=True).agg(
        count=("target", "size"),
        observed=("target", "mean"),
        predicted=("probability", "mean"),
    )
    return float((grouped["count"] / len(frame) * (grouped["observed"] - grouped["predicted"]).abs()).sum())


def probability_metrics(
    target: pd.Series | np.ndarray,
    probability: np.ndarray,
    bins: int = 10,
) -> dict[str, float]:
    """Measure ranking and probability quality for one set of predictions."""
    target = np.asarray(target)
    probability = np.asarray(probability)
    return {
        "pr_auc": float(average_precision_score(target, probability)),
        "roc_auc": float(roc_auc_score(target, probability)),
        "brier_score": float(brier_score_loss(target, probability)),
        "expected_calibration_error": expected_calibration_error(target, probability, bins),
    }


def cross_validated_calibration(
    raw_probability: np.ndarray,
    target: pd.Series,
    method: str,
    folds: int,
    seed: int,
) -> np.ndarray:
    """Calibrate validation predictions without scoring a row used to fit its calibrator."""
    raw_probability = np.asarray(raw_probability)
    if method == "raw":
        return raw_probability.copy()
    calibrated = np.zeros(len(target))
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    for fit_index, score_index in cv.split(raw_probability, target):
        calibrator = ProbabilityCalibrator(method).fit(
            raw_probability[fit_index],
            target.iloc[fit_index],
            source_split="validation",
        )
        calibrated[score_index] = calibrator.predict(raw_probability[score_index])
    return calibrated


def select_calibration(results: pd.DataFrame, discrimination_tolerance: float) -> str:
    """Among methods preserving PR-AUC, favor Brier score and calibration error."""
    raw_pr_auc = results.loc[results["method"].eq("raw"), "pr_auc"].iloc[0]
    eligible = results[results["pr_auc"].ge(raw_pr_auc - discrimination_tolerance)].copy()
    eligible["selection_score"] = eligible["brier_score"].rank(method="min") + eligible[
        "expected_calibration_error"
    ].rank(method="min")
    preference = {"raw": 0, "sigmoid": 1, "isotonic": 2}
    eligible["simplicity"] = eligible["method"].map(preference)
    return str(eligible.sort_values(["selection_score", "simplicity"]).iloc[0]["method"])


def threshold_metrics(
    target: pd.Series | np.ndarray,
    probability: np.ndarray,
    threshold: float,
) -> dict[str, float | int]:
    """Measure classification results at one Commission-risk threshold."""
    target = np.asarray(target).astype(int)
    prediction = (np.asarray(probability) >= threshold).astype(int)
    true_positive = int(((prediction == 1) & (target == 1)).sum())
    true_negative = int(((prediction == 0) & (target == 0)).sum())
    false_positive = int(((prediction == 1) & (target == 0)).sum())
    false_negative = int(((prediction == 0) & (target == 1)).sum())
    return {
        "threshold": float(threshold),
        "commission_precision": float(precision_score(target, prediction, zero_division=0)),
        "commission_recall": float(recall_score(target, prediction, zero_division=0)),
        "staff_recall": float(true_negative / max(true_negative + false_positive, 1)),
        "f1": float(f1_score(target, prediction, zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(target, prediction)),
        "true_positive_count": true_positive,
        "true_negative_count": true_negative,
        "false_positive_count": false_positive,
        "false_negative_count": false_negative,
        "commission_risk_rate": float(prediction.mean()),
        "staff_rate": float(1 - prediction.mean()),
    }


def threshold_for_recall(
    target: pd.Series | np.ndarray,
    probability: np.ndarray,
    target_recall: float,
) -> float:
    """Return the highest threshold that captures the requested positive share."""
    # Only Commission cases determine the cutoff; higher thresholds flag fewer cases.
    target = np.asarray(target).astype(int)
    positive_probability = np.sort(np.asarray(probability)[target == 1])[::-1]
    if not len(positive_probability):
        raise ValueError("Threshold selection requires positive validation examples")
    index = min(len(positive_probability) - 1, int(np.ceil(target_recall * len(positive_probability))) - 1)
    return float(positive_probability[max(index, 0)])


def threshold_table(
    target: pd.Series,
    probability: np.ndarray,
    grid: np.ndarray,
    selected_thresholds: list[float],
) -> pd.DataFrame:
    """Evaluate a grid of thresholds plus the selected operating cutoffs."""
    thresholds = sorted(set(map(float, grid)) | set(selected_thresholds))
    return pd.DataFrame([threshold_metrics(target, probability, threshold) for threshold in thresholds])
