"""Train, evaluate, calibrate, and package the LPC review-pathway model."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import shutil
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import wandb
from catboost import CatBoostClassifier
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    precision_score,
    recall_score,
)

from .calibration import (
    ProbabilityCalibrator,
    cross_validated_calibration,
    probability_metrics,
    select_calibration,
    threshold_for_recall,
    threshold_metrics,
    threshold_table,
)
from .dataset_manifest import load_dataset_manifest, manifest_dataset_paths, sha256_file
from .feature_selection import logistic_pipeline
from .model_features import ModelFeatureTransformer
from .predictor import PathwayPredictor
from .training import TrainingOperations, run_training

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path(__file__).with_name("pathway_model_config.json")


@dataclass
class Candidate:
    name: str
    feature_set: str
    transformer: ModelFeatureTransformer
    model: object
    parameters: dict
    validation_raw: np.ndarray
    test_raw: np.ndarray
    calibration_method: str = "raw"
    calibrator: ProbabilityCalibrator | None = None
    validation_probability: np.ndarray | None = None
    test_probability: np.ndarray | None = None
    operating_modes: dict | None = None


def load_config(path: Path = DEFAULT_CONFIG) -> dict:
    """Load experiment settings and resolve repository paths."""
    config = json.loads(Path(path).read_text())
    for key in (
        "data_directory",
        "feature_recommendations",
        "evaluation_directory",
        "model_directory",
    ):
        config[key] = ROOT / config[key]
    return config


def period_label(period: list[str]) -> str:
    """Return a readable label for a configured date interval."""
    start = pd.Timestamp(period[0])
    end = pd.Timestamp(period[1])
    if start.month == start.day == end.month == end.day == 1 and end.year == start.year + 1:
        return str(start.year)
    return f"{period[0]} to {period[1]} (exclusive)"


def load_data(
    config: dict,
    dataset_manifest: Path | None = None,
    *,
    allow_legacy_input: bool = False,
) -> dict[str, pd.DataFrame]:
    """Read verified manifest datasets, allowing fixed paths only by explicit opt-in."""
    if dataset_manifest is None:
        if not allow_legacy_input:
            raise ValueError(
                "Training requires a dataset manifest; use --dataset-manifest or "
                "temporarily pass --allow-legacy-input"
            )
        warnings.warn(
            "Training from data/datasets/modeling is a temporary legacy path; "
            "use --dataset-manifest for new dataset-preparation runs.",
            DeprecationWarning,
            stacklevel=2,
        )
        paths = {
            "train": config["data_directory"] / "train.csv",
            "validation": config["data_directory"] / "validation.csv",
            "development_test": config["data_directory"] / "test.csv",
        }
    else:
        paths = manifest_dataset_paths(dataset_manifest)
    return {name: pd.read_csv(path, dtype=str, keep_default_na=False) for name, path in paths.items()}


def apply_manifest_periods(config: dict, manifest: dict) -> dict:
    """Use split boundaries from the dataset contract, not training settings."""
    try:
        splits = manifest["dataset_preparation"]["resolved_config"]["splits"]
        periods = {
            "train": [splits["train_start"], splits["validation_start"]],
            "validation": [splits["validation_start"], splits["test_start"]],
            "development_test": [splits["test_start"], splits["test_end"]],
        }
    except (KeyError, TypeError) as error:
        raise ValueError("Dataset manifest is missing resolved split dates") from error
    return {**config, "periods": periods}


def encode_target(frame: pd.DataFrame, config: dict) -> pd.Series:
    """Encode Commission as one and Staff as zero."""
    values = frame[config["target"]]
    allowed = {"STAFF", config["positive_label"]}
    if not set(values.unique()) <= allowed:
        raise ValueError("Model data contain an unsupported review type")
    return values.eq(config["positive_label"]).astype(int)


def validate_temporal_data(data: dict[str, pd.DataFrame], config: dict) -> None:
    """Reject incorrect periods before any model sees the data."""
    seen_dockets: set[str] = set()
    for split, frame in data.items():
        start, end = config["periods"][split]
        dates = pd.to_datetime(frame[config["date_column"]], errors="raise")
        if not (dates.ge(start).all() and dates.lt(end).all()):
            raise ValueError(f"{split} contains rows outside {start} to {end}")
        dockets = set(frame["audit_docket"])
        if seen_dockets & dockets:
            raise ValueError("A docket appears in more than one temporal split")
        seen_dockets |= dockets


def load_feature_sets(
    train: pd.DataFrame,
    config: dict,
) -> tuple[ModelFeatureTransformer, ModelFeatureTransformer]:
    """Build full and compact schemas using training vocabulary only."""
    temporary = ModelFeatureTransformer.from_training_data(
        train,
        config["categorical_features"],
        config["work_token_column"],
        config["categorical_features"],
        config["feature_schema_version"],
    )
    full_features = config["categorical_features"] + temporary.work_tokens
    leakage = set(config["excluded_leakage_features"])
    if leakage & set(full_features):
        raise ValueError("A known leakage field entered the full feature set")
    recommendations = pd.read_csv(config["feature_recommendations"])
    production_ready = set(
        recommendations.loc[
            recommendations["recommendation"].isin(["KEEP", "KEEP_ENGINEERED"]),
            "feature",
        ]
    )
    compact_features = [feature for feature in full_features if feature in production_ready]
    if not compact_features:
        raise ValueError("The compact feature recommendation is empty")
    full = ModelFeatureTransformer.from_training_data(
        train,
        config["categorical_features"],
        config["work_token_column"],
        full_features,
        config["feature_schema_version"],
    )
    compact = ModelFeatureTransformer.from_training_data(
        train,
        config["categorical_features"],
        config["work_token_column"],
        compact_features,
        config["feature_schema_version"],
    )
    return full, compact


def catboost_model(parameters: dict, config: dict) -> CatBoostClassifier:
    """Build a CatBoost classifier with the experiment settings."""
    options = {
        **parameters,
        "loss_function": "Logloss",
        "random_seed": config["random_seed"],
        "verbose": False,
        "allow_writing_files": False,
    }
    if config["class_weights"] is not None:
        options["class_weights"] = config["class_weights"]
    return CatBoostClassifier(**options)


def train_logistic(
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    transformer: ModelFeatureTransformer,
    config: dict,
) -> Candidate:
    """Fit the logistic baseline and score later time periods."""
    X = {name: transformer.transform_frame(frame) for name, frame in data.items()}
    tokens = [feature for feature in transformer.work_tokens if feature in transformer.model_features]
    categorical = [feature for feature in config["categorical_features"] if feature in transformer.model_features]
    model = logistic_pipeline(categorical, tokens)
    model.fit(X["train"], target["train"])
    return Candidate(
        name="logistic_baseline",
        feature_set="full",
        transformer=transformer,
        model=model,
        parameters={"penalty": "L2", "class_weights": None},
        validation_raw=model.predict_proba(X["validation"])[:, 1],
        test_raw=model.predict_proba(X["development_test"])[:, 1],
    )


def train_catboost(
    name: str,
    feature_set: str,
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    transformer: ModelFeatureTransformer,
    config: dict,
) -> Candidate:
    """Pick CatBoost settings by 2024 PR-AUC, then score the untouched 2025 rows."""
    X = {split: transformer.transform_frame(frame) for split, frame in data.items()}
    categorical = [feature for feature in config["categorical_features"] if feature in transformer.model_features]
    models = []
    for parameters in config["catboost_search"]:
        model = catboost_model(parameters, config)
        model.fit(
            X["train"],
            target["train"],
            cat_features=categorical,
            eval_set=(X["validation"], target["validation"]),
            early_stopping_rounds=config["early_stopping_rounds"],
        )
        probability = model.predict_proba(X["validation"])[:, 1]
        score = average_precision_score(target["validation"], probability)
        models.append((score, model, parameters))
    _, best_model, best_parameters = max(models, key=lambda item: item[0])
    return Candidate(
        name=name,
        feature_set=feature_set,
        transformer=transformer,
        model=best_model,
        parameters={**best_parameters, "class_weights": config["class_weights"]},
        validation_raw=best_model.predict_proba(X["validation"])[:, 1],
        test_raw=best_model.predict_proba(X["development_test"])[:, 1],
    )


def calibrate_candidate(
    candidate: Candidate,
    target: dict[str, pd.Series],
    config: dict,
) -> list[dict]:
    """Choose calibration using 2024 only, then freeze it for 2025."""
    validation_results = []
    validation_predictions = {}
    for method in config["calibration_methods"]:
        probability = cross_validated_calibration(
            candidate.validation_raw,
            target["validation"],
            method,
            config["calibration_folds"],
            config["random_seed"],
        )
        validation_predictions[method] = probability
        validation_results.append(
            {
                "model": candidate.name,
                "method": method,
                "split": "validation_oof",
                **probability_metrics(
                    target["validation"],
                    probability,
                    config["calibration_bins"],
                ),
            }
        )
    validation_frame = pd.DataFrame(validation_results)
    method = select_calibration(
        validation_frame,
        config["calibration_pr_auc_tolerance"],
    )
    calibrator = ProbabilityCalibrator(method).fit(
        candidate.validation_raw,
        target["validation"],
        source_split="validation",
    )
    candidate.calibration_method = method
    candidate.calibrator = calibrator
    candidate.validation_probability = validation_predictions[method]
    candidate.test_probability = calibrator.predict(candidate.test_raw)
    test_results = []
    for calibration_method in config["calibration_methods"]:
        fitted = ProbabilityCalibrator(calibration_method).fit(
            candidate.validation_raw,
            target["validation"],
            source_split="validation",
        )
        probability = fitted.predict(candidate.test_raw)
        test_results.append(
            {
                "model": candidate.name,
                "method": calibration_method,
                "split": "development_test",
                **probability_metrics(
                    target["development_test"],
                    probability,
                    config["calibration_bins"],
                ),
            }
        )
    for row in validation_results + test_results:
        row["selected"] = row["method"] == method
    return validation_results + test_results


def describe_operating_mode(name: str, values: dict, config: dict) -> dict:
    """Attach policy meaning to exact validation-derived threshold metrics."""
    settings = config["operating_modes"][name]
    return {
        "name": name,
        **values,
        "validation_period": period_label(config["periods"]["validation"]),
        "flag_rate": values["commission_risk_rate"],
        "definition": settings["definition"],
        "selection_rationale": settings["selection_rationale"],
    }


def choose_operating_modes(
    candidate: Candidate,
    target: dict[str, pd.Series],
    config: dict,
) -> dict:
    """Choose each review threshold from validation-period recall."""
    modes = {}
    for name, settings in config["operating_modes"].items():
        threshold = threshold_for_recall(
            target["validation"],
            candidate.validation_probability,
            settings["target_commission_recall"],
        )
        values = {
            "target_commission_recall": settings["target_commission_recall"],
            **threshold_metrics(
                target["validation"],
                candidate.validation_probability,
                threshold,
            ),
        }
        modes[name] = describe_operating_mode(name, values, config)
    candidate.operating_modes = modes
    return modes


def model_comparison(
    candidates: list[Candidate],
    target: dict[str, pd.Series],
    config: dict,
) -> pd.DataFrame:
    """Compare calibrated model quality and threshold results by period."""
    rows = []
    default_mode = config["default_operating_mode"]
    for candidate in candidates:
        threshold = candidate.operating_modes[default_mode]["threshold"]
        validation = probability_metrics(
            target["validation"],
            candidate.validation_probability,
            config["calibration_bins"],
        )
        test = probability_metrics(
            target["development_test"],
            candidate.test_probability,
            config["calibration_bins"],
        )
        validation_threshold = threshold_metrics(
            target["validation"],
            candidate.validation_probability,
            threshold,
        )
        test_threshold = threshold_metrics(
            target["development_test"],
            candidate.test_probability,
            threshold,
        )
        rows.append(
            {
                "model": candidate.name,
                "feature_set": candidate.feature_set,
                "feature_count": len(candidate.transformer.model_features),
                "calibration_method": candidate.calibration_method,
                "selected_threshold": threshold,
                "validation_pr_auc": validation["pr_auc"],
                "development_test_pr_auc": test["pr_auc"],
                "temporal_pr_auc_delta": test["pr_auc"] - validation["pr_auc"],
                "validation_roc_auc": validation["roc_auc"],
                "development_test_roc_auc": test["roc_auc"],
                "validation_brier": validation["brier_score"],
                "development_test_brier": test["brier_score"],
                "validation_ece": validation["expected_calibration_error"],
                "development_test_ece": test["expected_calibration_error"],
                "validation_commission_precision": validation_threshold["commission_precision"],
                "validation_commission_recall": validation_threshold["commission_recall"],
                "validation_flag_rate": validation_threshold["commission_risk_rate"],
                "development_test_commission_precision": test_threshold["commission_precision"],
                "development_test_commission_recall": test_threshold["commission_recall"],
                "development_test_flag_rate": test_threshold["commission_risk_rate"],
                "parameters": json.dumps(candidate.parameters, sort_keys=True),
            }
        )
    return pd.DataFrame(rows)


def choose_production_candidate(
    candidates: list[Candidate],
    comparison: pd.DataFrame,
    config: dict,
) -> Candidate:
    """Prefer the smaller model when its 2024 PR-AUC is close enough to full."""
    full_score = comparison.loc[
        comparison["model"].eq("catboost_full"),
        "validation_pr_auc",
    ].iloc[0]
    compact_score = comparison.loc[
        comparison["model"].eq("catboost_compact"),
        "validation_pr_auc",
    ].iloc[0]
    selected_name = (
        "catboost_compact" if compact_score >= full_score - config["compact_pr_auc_tolerance"] else "catboost_full"
    )
    return next(candidate for candidate in candidates if candidate.name == selected_name)


def safe_group_metrics(
    name: str,
    value: str,
    split: str,
    target: pd.Series,
    probability: np.ndarray,
    mask: pd.Series | np.ndarray,
    threshold: float,
    minimum_positives: int,
) -> dict:
    """Score one subgroup and flag results with few Commission cases."""
    mask = np.asarray(mask)
    y = target.to_numpy()[mask]
    p = np.asarray(probability)[mask]
    positives = int(y.sum())
    prediction = p >= threshold
    return {
        "dimension": name,
        "group": value,
        "split": split,
        "n": len(y),
        "positive_count": positives,
        "positive_rate": float(y.mean()) if len(y) else np.nan,
        "pr_auc": float(average_precision_score(y, p)) if positives and positives < len(y) else np.nan,
        "commission_precision": float(precision_score(y, prediction, zero_division=0)) if len(y) else np.nan,
        "commission_recall": float(recall_score(y, prediction, zero_division=0)) if len(y) else np.nan,
        "brier_score": float(brier_score_loss(y, p)) if len(y) else np.nan,
        "mean_probability": float(p.mean()) if len(p) else np.nan,
        "median_probability": float(np.median(p)) if len(p) else np.nan,
        "probability_p25": float(np.quantile(p, 0.25)) if len(p) else np.nan,
        "probability_p75": float(np.quantile(p, 0.75)) if len(p) else np.nan,
        "sufficient_positive_count": positives >= minimum_positives,
        "note": (
            ""
            if positives >= minimum_positives
            else "Interpret cautiously: fewer than the configured positive minimum."
        ),
    }


def seen_group(values: pd.Series, training_values: pd.Series) -> pd.Series:
    """Label identifiers as seen or unseen without changing their values."""
    return values.isin(set(training_values)).map({True: "SEEN", False: "UNSEEN"})


def borough_robustness(
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    probability: dict[str, np.ndarray],
    threshold: float,
    config: dict,
) -> pd.DataFrame:
    """Compare prediction results across boroughs."""
    rows = []
    for split in ("validation", "development_test"):
        for borough in sorted(data[split]["feature_borough"].unique()):
            rows.append(
                safe_group_metrics(
                    "borough",
                    borough,
                    split,
                    target[split],
                    probability[split],
                    data[split]["feature_borough"].eq(borough),
                    threshold,
                    config["minimum_subgroup_positives"],
                )
            )
    return pd.DataFrame(rows)


def geographic_robustness(
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    probability: dict[str, np.ndarray],
    threshold: float,
    config: dict,
) -> pd.DataFrame:
    """Check seen blocks and designation groups for uneven performance."""
    rows = []
    for split in ("validation", "development_test"):
        groups = seen_group(
            data[split]["feature_borough_block"],
            data["train"]["feature_borough_block"],
        )
        for group in ("SEEN", "UNSEEN"):
            rows.append(
                safe_group_metrics(
                    "borough_block",
                    group,
                    split,
                    target[split],
                    probability[split],
                    groups.eq(group),
                    threshold,
                    config["minimum_subgroup_positives"],
                )
            )
        for status in sorted(data[split]["feature_is_historic_district"].unique()):
            rows.append(
                safe_group_metrics(
                    "historic_district_flag",
                    status,
                    split,
                    target[split],
                    probability[split],
                    data[split]["feature_is_historic_district"].eq(status),
                    threshold,
                    config["minimum_subgroup_positives"],
                )
            )
    rows.extend(
        [
            {
                "dimension": "BBL",
                "group": "UNAVAILABLE",
                "split": "all",
                "n": 0,
                "positive_count": 0,
                "positive_rate": np.nan,
                "pr_auc": np.nan,
                "commission_precision": np.nan,
                "commission_recall": np.nan,
                "brier_score": np.nan,
                "mean_probability": np.nan,
                "median_probability": np.nan,
                "probability_p25": np.nan,
                "probability_p75": np.nan,
                "sufficient_positive_count": False,
                "note": "The modeling CSV does not contain BBL, so seen/unseen BBL cannot be measured.",
            },
            {
                "dimension": "historic_district_name",
                "group": "UNAVAILABLE",
                "split": "all",
                "n": 0,
                "positive_count": 0,
                "positive_rate": np.nan,
                "pr_auc": np.nan,
                "commission_precision": np.nan,
                "commission_recall": np.nan,
                "brier_score": np.nan,
                "mean_probability": np.nan,
                "median_probability": np.nan,
                "probability_p25": np.nan,
                "probability_p75": np.nan,
                "sufficient_positive_count": False,
                "note": "The modeling CSV contains a district flag but no historic-district name.",
            },
        ]
    )
    return pd.DataFrame(rows)


def worktype_robustness(
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    probability: dict[str, np.ndarray],
    threshold: float,
    transformer: ModelFeatureTransformer,
    config: dict,
) -> pd.DataFrame:
    """Measure performance for worktype groups and selected modifiers."""
    work_families = [
        token
        for token in transformer.work_tokens
        if token.startswith("work_") and "__" not in token and token not in {"work_unknown", "work_mapping_ambiguous"}
    ]
    semantic_contrasts = [
        "underpinning_status_present",
        "underpinning_status_absent",
        "illumination_status_illuminated",
        "illumination_status_non_illuminated",
        "occupiable_status_occupiable",
        "facade_locations_primary_facade",
    ]
    tokens = work_families + [token for token in semantic_contrasts if token in transformer.work_tokens]
    rows = []
    for split in ("validation", "development_test"):
        expanded = transformer.transform_frame(data[split])
        for token in tokens:
            if token not in expanded:
                continue
            mask = expanded[token].eq(1)
            if not mask.any():
                continue
            rows.append(
                safe_group_metrics(
                    "worktype",
                    token,
                    split,
                    target[split],
                    probability[split],
                    mask,
                    threshold,
                    config["minimum_subgroup_positives"],
                )
            )
    return pd.DataFrame(rows)


def regulatory_change_analysis(
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    probability: dict[str, np.ndarray],
    threshold: float,
    config: dict,
) -> pd.DataFrame:
    """Compare results before and after a configured rule date."""
    effective_date = config.get("regulatory_change_date")
    if not effective_date:
        return pd.DataFrame(
            [
                {
                    "period": "UNAVAILABLE",
                    "effective_date": "",
                    "n": 0,
                    "positive_count": 0,
                    "pr_auc": np.nan,
                    "commission_precision": np.nan,
                    "commission_recall": np.nan,
                    "brier_score": np.nan,
                    "note": (
                        "No exact July 2024 effective date is documented in the repository. "
                        "Set regulatory_change_date in pathway_model_config.json before running this comparison."
                    ),
                }
            ]
        )
    combined_rows = []
    for split in ("validation", "development_test"):
        frame = data[split].copy()
        frame["target"] = target[split].to_numpy()
        frame["probability"] = probability[split]
        combined_rows.append(frame)
    combined = pd.concat(combined_rows, ignore_index=True)
    dates = pd.to_datetime(combined[config["date_column"]])
    rows = []
    for name, mask in (("BEFORE", dates.lt(effective_date)), ("AFTER", dates.ge(effective_date))):
        metrics = safe_group_metrics(
            "regulatory_change",
            name,
            "validation_and_development_test",
            combined["target"],
            combined["probability"].to_numpy(),
            mask,
            threshold,
            config["minimum_subgroup_positives"],
        )
        rows.append(
            {
                "period": name,
                "effective_date": effective_date,
                "n": metrics["n"],
                "positive_count": metrics["positive_count"],
                "pr_auc": metrics["pr_auc"],
                "commission_precision": metrics["commission_precision"],
                "commission_recall": metrics["commission_recall"],
                "brier_score": metrics["brier_score"],
                "note": metrics["note"],
            }
        )
    return pd.DataFrame(rows)


def unknown_worktype_diagnostics(
    data: dict[str, pd.DataFrame],
    target: dict[str, pd.Series],
    probability: dict[str, np.ndarray],
    transformer: ModelFeatureTransformer,
) -> pd.DataFrame:
    """Summarize predictions for unknown or ambiguous work text."""
    statuses = {
        "UNKNOWN": "unknown_worktype_present",
        "MAPPING_AMBIGUOUS": "work_mapping_ambiguous",
        "MODIFIER_AMBIGUOUS": "modifier_scope_ambiguous",
    }
    rows = []
    for split in ("validation", "development_test"):
        expanded = transformer.transform_frame(data[split])
        dates = pd.to_datetime(data[split]["audit_received_date"])
        for status, token in statuses.items():
            mask = expanded[token].eq(1) if token in expanded else pd.Series(False, index=expanded.index)
            base = pd.DataFrame(
                {
                    "mask": mask,
                    "target": target[split],
                    "probability": probability[split],
                    "borough": data[split]["feature_borough"],
                    "month": dates.dt.to_period("M").astype(str),
                    "raw_worktype": data[split]["audit_worktypes"],
                }
            )
            selected = base[base["mask"]]
            if selected.empty:
                continue
            groups = [("overall", "ALL", selected)]
            groups += [("borough", str(value), group) for value, group in selected.groupby("borough")]
            groups += [("month", str(value), group) for value, group in selected.groupby("month")]
            common = selected["raw_worktype"].value_counts().head(10)
            groups += [
                ("raw_worktype", str(value), selected[selected["raw_worktype"].eq(value)]) for value in common.index
            ]
            for dimension, value, group in groups:
                rows.append(
                    {
                        "split": split,
                        "status": status,
                        "dimension": dimension,
                        "value": value,
                        "n": len(group),
                        "commission_count": int(group["target"].sum()),
                        "commission_rate": float(group["target"].mean()),
                        "mean_predicted_probability": float(group["probability"].mean()),
                        "median_predicted_probability": float(group["probability"].median()),
                    }
                )
    return pd.DataFrame(rows)


def worktype_rule_metadata() -> dict:
    """Record the worktype rule version and file hashes."""
    directory = ROOT / "data/normalization/worktypes"
    files = ["taxonomy.json", "modifiers.json"]
    metadata = {"files": {}}
    for name in files:
        contents = (directory / name).read_bytes()
        metadata["files"][name] = {"sha256": hashlib.sha256(contents).hexdigest()}
    taxonomy = json.loads((directory / "taxonomy.json").read_text())
    metadata["version"] = taxonomy["version"]
    return metadata


def package_model(
    candidate: Candidate,
    comparison: pd.DataFrame,
    thresholds: dict,
    config: dict,
    dataset_manifest: dict | None = None,
    dataset_manifest_path: Path | None = None,
) -> Path:
    """Save the selected model, calibrator, schema, and thresholds together."""
    rules = worktype_rule_metadata()
    default_threshold = thresholds["operating_modes"][thresholds["default_mode"]]["threshold"]
    directory = config["model_directory"]
    directory.mkdir(parents=True, exist_ok=True)
    candidate.model.save_model(str(directory / "model.cbm"))
    with (directory / "calibrator.pkl").open("wb") as file:
        pickle.dump(candidate.calibrator, file)
    metadata = {
        "model_name": config["model_name"],
        "model_version": config["model_version"],
        "algorithm": "CatBoostClassifier",
        "target": "P(Commission review | prediction-time application information)",
        "positive_class": config["positive_label"],
        "feature_set": candidate.feature_set,
        "feature_count": len(candidate.transformer.model_features),
        "feature_schema_version": config["feature_schema_version"],
        "worktype_normalization_version": rules["version"],
        "calibration_method": candidate.calibration_method,
        "operating_threshold": default_threshold,
        "training_period": config["periods"]["train"],
        "validation_period": config["periods"]["validation"],
        "development_test_period": config["periods"]["development_test"],
        "preprocessing": "ModelFeatureTransformer",
        "preprocessing_version": config["feature_schema_version"],
        "categorical_handling": "CatBoost native string categories",
        "parameters": candidate.parameters,
        "model_status": "LOCAL",
        "default_operating_mode": config["default_operating_mode"],
    }
    if dataset_manifest is not None:
        metadata["dataset_manifest"] = dataset_manifest
    if dataset_manifest_path is not None:
        metadata["dataset_manifest_sha256"] = sha256_file(dataset_manifest_path)
        shutil.copyfile(dataset_manifest_path, directory / "dataset_manifest.json")
    (directory / "model_metadata.json").write_text(json.dumps(metadata, indent=2))
    (directory / "feature_schema.json").write_text(json.dumps(candidate.transformer.to_dict(), indent=2))
    (directory / "feature_list.json").write_text(json.dumps(candidate.transformer.model_features, indent=2))
    (directory / "thresholds.json").write_text(json.dumps(thresholds, indent=2))
    (directory / "worktype_rules.json").write_text(json.dumps(rules, indent=2))
    selected_evaluation = comparison[comparison["model"].eq(candidate.name)].iloc[0].to_dict()
    (directory / "evaluation_summary.json").write_text(
        json.dumps(selected_evaluation, indent=2, default=lambda value: value.item())
    )
    return directory


def run_all(
    config_path: Path = DEFAULT_CONFIG,
    dataset_manifest_path: Path | None = None,
    *,
    allow_legacy_input: bool = False,
    model_directory: Path | None = None,
    evaluation_directory: Path | None = None,
) -> Path:
    """Train candidates, choose with 2024 data, inspect 2025, and save one bundle."""
    if dataset_manifest_path is None and not allow_legacy_input:
        raise ValueError(
            "Training requires a dataset manifest; use --dataset-manifest or " "temporarily pass --allow-legacy-input"
        )
    config = load_config(config_path)
    if model_directory is not None:
        config["model_directory"] = Path(model_directory)
    if evaluation_directory is not None:
        config["evaluation_directory"] = Path(evaluation_directory)
    dataset_manifest = None
    if dataset_manifest_path is not None:
        dataset_manifest = load_dataset_manifest(dataset_manifest_path)
        config = apply_manifest_periods(config, dataset_manifest)

    run = wandb.init(
        entity="jussan-sbn-harvard-university",
        project="landmarkers-ai",
        mode=os.getenv("WANDB_MODE", "online"),
        name=f"{config['model_name']}-{config['model_version']}",
        config={
            "model_name": config["model_name"],
            "model_version": config["model_version"],
            "random_seed": config["random_seed"],
            "calibration_methods": config["calibration_methods"],
            "default_operating_mode": config["default_operating_mode"],
        },
    )
    output = config["evaluation_directory"]
    output.mkdir(parents=True, exist_ok=True)
    data = load_data(
        config,
        dataset_manifest_path,
        allow_legacy_input=allow_legacy_input,
    )
    validate_temporal_data(data, config)
    target = {split: encode_target(frame, config) for split, frame in data.items()}
    full_transformer, compact_transformer = load_feature_sets(data["train"], config)

    result = run_training(
        data=data,
        target=target,
        config=config,
        full_transformer=full_transformer,
        compact_transformer=compact_transformer,
        operations=TrainingOperations(
            train_logistic=train_logistic,
            train_catboost=train_catboost,
            calibrate_candidate=calibrate_candidate,
            choose_operating_modes=choose_operating_modes,
            model_comparison=model_comparison,
            choose_production_candidate=choose_production_candidate,
            threshold_table=threshold_table,
            borough_robustness=borough_robustness,
            geographic_robustness=geographic_robustness,
            worktype_robustness=worktype_robustness,
            regulatory_change_analysis=regulatory_change_analysis,
            unknown_worktype_diagnostics=unknown_worktype_diagnostics,
        ),
    )
    calibration = result.calibration
    calibration.to_csv(output / "calibration_results.csv", index=False)
    comparison = result.comparison
    comparison.to_csv(output / "model_comparison.csv", index=False)

    # wandb: log the comparison metrics for all three candidate models
    run.log(
        {
            "model_comparison": wandb.Table(
                dataframe=comparison,
            ),
        }
    )

    # wandb: log the calibration results
    run.log(
        {
            "calibration_results": wandb.Table(
                dataframe=calibration,
            ),
        }
    )

    # All model choices use validation results; 2025 is reported after selection.
    selected = result.selected

    # wandb: record which candidate model was selected for production.
    run.summary["selected_candidate"] = selected.name

    thresholds = result.thresholds
    thresholds.to_csv(output / "threshold_analysis.csv", index=False)
    threshold_document = result.threshold_document
    for name, diagnostic in result.diagnostics.items():
        diagnostic.to_csv(output / f"{name}.csv", index=False)
    # Reload the saved bundle once to catch a mismatch between training and inference.
    bundle = package_model(
        selected,
        comparison,
        threshold_document,
        config,
        dataset_manifest,
        dataset_manifest_path,
    )

    # wandb: create an artifact for the final selected model bundle.
    model_artifact = wandb.Artifact(
        name=f"{config['model_name']}-{config['model_version']}",
        type="model",
        metadata={
            "selected_candidate": selected.name,
            "feature_schema_version": config["feature_schema_version"],
        },
    )

    # wandb: add all files in the model bundle to the artifact.
    model_artifact.add_dir(str(bundle))

    # wandb: upload the model artifact to the experiment.
    run.log_artifact(model_artifact)

    # Verify deterministic inference after packaging
    loaded = PathwayPredictor(bundle)
    sample_input = {feature: data["validation"].iloc[0][feature] for feature in loaded.transformer.required_inputs}
    first = loaded.predict(sample_input)
    second = loaded.predict(sample_input)
    if first != second:
        # wandb: close the run before reporting the failure.
        run.finish()
        raise ValueError("Packaged inference is not deterministic")
    print(f"Model evaluation: {output}")
    print(f"Packaged model: {bundle}")
    print(f"Selected candidate: {selected.name}")

    # wandb: close and finalize the experiment run.
    run.finish()

    return bundle


def arguments() -> argparse.Namespace:
    """Read training or prediction command-line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["all", "predict"])
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dataset-manifest", type=Path)
    parser.add_argument(
        "--allow-legacy-input",
        action="store_true",
        help="temporarily allow fixed data/datasets/modeling input paths",
    )
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--input-json", type=Path)
    parser.add_argument("--operating-mode")
    return parser.parse_args()


def main() -> None:
    """Run training or score one saved JSON application."""
    args = arguments()
    if args.command == "all":
        if args.dataset_manifest is None and not args.allow_legacy_input:
            raise SystemExit("all requires --dataset-manifest; use --allow-legacy-input only during migration")
        run_all(
            args.config,
            args.dataset_manifest,
            allow_legacy_input=args.allow_legacy_input,
        )
        return
    if args.bundle is None or args.input_json is None:
        raise SystemExit("predict requires --bundle and --input-json")
    predictor = PathwayPredictor(args.bundle)
    application = json.loads(args.input_json.read_text())
    print(json.dumps(predictor.predict(application, args.operating_mode), indent=2))


if __name__ == "__main__":
    main()
