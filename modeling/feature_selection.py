"""Run the reproducible feature-selection analysis for review type."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from scipy.stats import chi2_contingency
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.feature_selection import mutual_info_classif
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
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from .model_features import expand_features

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path(__file__).with_name("feature_selection_config.json")

# Data loading and feature review


def load_config(path: Path = DEFAULT_CONFIG) -> dict:
    """Load paths, features, and reproducibility settings."""
    config = json.loads(Path(path).read_text())
    config["data_directory"] = ROOT / config["data_directory"]
    config["output_directory"] = ROOT / config["output_directory"]
    return config


def load_splits(config: dict) -> dict[str, pd.DataFrame]:
    """Read the three existing temporal splits as strings."""
    return {
        split: pd.read_csv(
            config["data_directory"] / f"{split}.csv",
            dtype=str,
            keep_default_na=False,
        )
        for split in ("train", "validation", "test")
    }


def encode_target(values: pd.Series, positive_label: str = "COMMISSION") -> pd.Series:
    """Encode Commission as 1 and Staff as 0, rejecting unknown labels."""
    labels = set(values.dropna().unique())
    expected = {positive_label, "STAFF"}
    if not labels or not labels <= expected:
        raise ValueError(f"Expected review labels {sorted(expected)}, received {sorted(labels)}")
    return values.eq(positive_label).astype(int)


def feature_groups(tokens: list[str], config: dict) -> dict[str, list[str]]:
    """Return the domain groups used in ablation experiments."""
    location = ["feature_borough", "feature_borough_block"]
    designation = [name for name in config["categorical_features"] if name not in location]
    base_work = [token for token in tokens if "__" not in token]
    return {
        "location_only": location,
        "proposed_work_only": tokens,
        "location_plus_work": location + tokens,
        "location_work_designation": location + designation + base_work,
        "full_leakage_safe": config["categorical_features"] + tokens,
    }


def feature_family(feature: str, config: dict) -> str:
    """Name the source family for a model feature."""
    if feature in config["source_features"]:
        return config["source_features"][feature]["family"]
    if "__" in feature:
        return "work_interaction"
    return "proposed_work"


def audit_features(frame: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Describe every source column and make leakage decisions explicit."""
    rows = []
    for name in frame.columns:
        series = frame[name]
        if name == config["target"]:
            metadata = {
                "family": "target",
                "available_at_prediction": False,
                "leakage_risk": "high",
                "recommendation": "EXCLUDE",
                "explanation": "Prediction target; never include it among predictors.",
            }
        else:
            metadata = config["source_features"].get(
                name,
                {
                    "family": "unknown",
                    "available_at_prediction": "uncertain",
                    "leakage_risk": "high",
                    "recommendation": "EXCLUDE",
                    "explanation": "Unreviewed field; exclude until its timing and meaning are confirmed.",
                },
            )
        nonmissing = series[series.ne("") & series.notna()]
        rows.append(
            {
                "feature": name,
                "dtype": str(series.dtype),
                "example_values": " | ".join(map(str, nonmissing.drop_duplicates().head(3))),
                "missing_percent": round(100 * (series.eq("") | series.isna()).mean(), 3),
                "unique_count": int(nonmissing.nunique()),
                **metadata,
            }
        )
    return pd.DataFrame(rows)


def cramers_v(values: pd.Series, target: pd.Series) -> tuple[float, float, float]:
    """Return chi-square, p-value, and bias-corrected Cramer's V."""
    table = pd.crosstab(values.fillna("UNKNOWN"), target)
    if min(table.shape) < 2:
        return 0.0, 1.0, 0.0
    chi2, p_value, _, _ = chi2_contingency(table)
    observations = table.to_numpy().sum()
    phi2 = chi2 / observations
    rows, columns = table.shape
    corrected_phi2 = max(0.0, phi2 - ((columns - 1) * (rows - 1)) / (observations - 1))
    corrected_rows = rows - ((rows - 1) ** 2) / (observations - 1)
    corrected_columns = columns - ((columns - 1) ** 2) / (observations - 1)
    denominator = min(corrected_columns - 1, corrected_rows - 1)
    return float(chi2), float(p_value), float(np.sqrt(corrected_phi2 / denominator)) if denominator > 0 else 0.0


def univariate_analysis(X: pd.DataFrame, y: pd.Series, config: dict) -> pd.DataFrame:
    """Measure individual association without treating p-values as selection rules."""
    rows = []
    categorical = set(config["categorical_features"])
    for name in X.columns:
        values = X[name].fillna("UNKNOWN")
        chi2, p_value, association = cramers_v(values, y)
        codes, _ = pd.factorize(values, sort=True)
        mutual_information = mutual_info_classif(
            codes.reshape(-1, 1),
            y,
            discrete_features=True,
            random_state=config["random_seed"],
        )[0]
        rates = pd.DataFrame({"value": values, "target": y}).groupby("value")["target"].agg(["size", "mean"])
        eligible_rates = rates[rates["size"] >= 10]
        strongest = eligible_rates["mean"].idxmax() if not eligible_rates.empty else rates["mean"].idxmax()
        rows.append(
            {
                "feature": name,
                "feature_family": feature_family(name, config),
                "feature_type": "categorical" if name in categorical else "binary_indicator",
                "unique_count": int(values.nunique()),
                "missing_percent": round(100 * values.eq("UNKNOWN").mean(), 3),
                "chi_square": chi2,
                "chi_square_p_value": p_value,
                "cramers_v": association,
                "mutual_information": float(mutual_information),
                "present_count": int(values.astype(str).eq("1").sum()) if name not in categorical else "",
                "present_target_rate": (
                    float(y[values.astype(str).eq("1")].mean())
                    if name not in categorical and values.astype(str).eq("1").any()
                    else ""
                ),
                "highest_rate_category": strongest,
                "highest_rate_category_count": int(rates.loc[strongest, "size"]),
                "highest_target_rate": float(rates.loc[strongest, "mean"]),
            }
        )
    return (
        pd.DataFrame(rows)
        .sort_values(
            ["mutual_information", "cramers_v"],
            ascending=False,
        )
        .reset_index(drop=True)
    )


def classification_metrics(y: pd.Series, probability: np.ndarray) -> dict[str, float]:
    """Calculate imbalance-aware ranking, classification, and calibration metrics."""
    probability = np.asarray(probability)
    prediction = (probability >= 0.5).astype(int)
    return {
        "pr_auc": average_precision_score(y, probability),
        "roc_auc": roc_auc_score(y, probability),
        "f1": f1_score(y, prediction, zero_division=0),
        "precision": precision_score(y, prediction, zero_division=0),
        "recall": recall_score(y, prediction, zero_division=0),
        "balanced_accuracy": balanced_accuracy_score(y, prediction),
        "brier_score": brier_score_loss(y, probability),
    }


SCORING = {
    "pr_auc": "average_precision",
    "roc_auc": "roc_auc",
    "f1": "f1",
    "precision": "precision",
    "recall": "recall",
    "balanced_accuracy": "balanced_accuracy",
    "brier_score": "neg_brier_score",
}

# Model fitting and evaluation


def logistic_pipeline(
    categorical: list[str],
    tokens: list[str],
    *,
    penalty: str = "l2",
    C: float = 1.0,
) -> Pipeline:
    """Fit all categorical preprocessing inside the model pipeline."""
    preprocessing = ColumnTransformer(
        [
            ("categorical", OneHotEncoder(handle_unknown="ignore"), categorical),
            ("work", "passthrough", tokens),
        ]
    )
    solver = "liblinear" if penalty == "l1" else "lbfgs"
    return Pipeline(
        [
            ("preprocessing", preprocessing),
            (
                "model",
                LogisticRegression(
                    C=C,
                    l1_ratio=1.0 if penalty == "l1" else 0.0,
                    solver=solver,
                    max_iter=2000,
                ),
            ),
        ]
    )


def original_feature_name(encoded_name: str, categorical: list[str]) -> str:
    """Map an encoded logistic coefficient back to its source feature."""
    if encoded_name.startswith("work__"):
        return encoded_name.removeprefix("work__")
    value = encoded_name.removeprefix("categorical__")
    for feature in sorted(categorical, key=len, reverse=True):
        if value == feature or value.startswith(f"{feature}_"):
            return feature
    return value


def coefficient_table(model: Pipeline, categorical: list[str], fold: int | str) -> pd.DataFrame:
    """Return interpretable L1 coefficients and original feature names."""
    names = model["preprocessing"].get_feature_names_out()
    coefficients = model["model"].coef_[0]
    return pd.DataFrame(
        {
            "fold": fold,
            "encoded_feature": names,
            "feature": [original_feature_name(name, categorical) for name in names],
            "coefficient": coefficients,
            "absolute_coefficient": np.abs(coefficients),
            "selected": np.abs(coefficients) > 1e-12,
            "direction": np.where(coefficients > 0, "COMMISSION", np.where(coefficients < 0, "STAFF", "ZERO")),
        }
    )


def cv_result_row(model_name: str, result: dict) -> dict:
    """Summarize cross-validation scores as one comparison row."""
    row = {"model": model_name, "evaluation": "stratified_cv", "threshold": 0.5}
    for metric in SCORING:
        values = np.asarray(result[f"test_{metric}"])
        if metric == "brier_score":
            values = -values
        row[metric] = float(values.mean())
        row[f"{metric}_std"] = float(values.std())
    return row


def heldout_result_row(model_name: str, split: str, y: pd.Series, probability: np.ndarray) -> dict:
    """Summarize validation or test scores as one comparison row."""
    return {
        "model": model_name,
        "evaluation": split,
        "threshold": 0.5,
        **classification_metrics(y, probability),
    }


def catboost_model(config: dict, seed_offset: int = 0) -> CatBoostClassifier:
    """Create a repeatable CatBoost model for feature-selection experiments."""
    settings = config["catboost"]
    return CatBoostClassifier(
        iterations=settings["iterations"],
        depth=settings["depth"],
        learning_rate=settings["learning_rate"],
        loss_function="Logloss",
        random_seed=config["random_seed"] + seed_offset,
        verbose=False,
        allow_writing_files=False,
    )


def catboost_cross_validation(
    X: pd.DataFrame,
    y: pd.Series,
    config: dict,
) -> tuple[dict, pd.DataFrame]:
    """Evaluate CatBoost and retain fold-level feature importance for stability."""
    cv = StratifiedKFold(
        n_splits=config["cv_folds"],
        shuffle=True,
        random_state=config["random_seed"],
    )
    metrics, importances = [], []
    categorical = config["categorical_features"]
    for fold, (train_index, valid_index) in enumerate(cv.split(X, y), start=1):
        model = catboost_model(config, fold)
        model.fit(
            X.iloc[train_index],
            y.iloc[train_index],
            cat_features=categorical,
            eval_set=(X.iloc[valid_index], y.iloc[valid_index]),
            early_stopping_rounds=30,
        )
        metrics.append(
            classification_metrics(
                y.iloc[valid_index],
                model.predict_proba(X.iloc[valid_index])[:, 1],
            )
        )
        importances.append(
            pd.DataFrame(
                {
                    "fold": fold,
                    "feature": X.columns,
                    "catboost_importance": model.get_feature_importance(),
                }
            )
        )
    result = {"model": "catboost", "evaluation": "stratified_cv", "threshold": 0.5}
    for metric in metrics[0]:
        values = np.array([row[metric] for row in metrics])
        result[metric] = float(values.mean())
        result[f"{metric}_std"] = float(values.std())
    return result, pd.concat(importances, ignore_index=True)


def permutation_importance(
    model: CatBoostClassifier,
    X: pd.DataFrame,
    y: pd.Series,
    config: dict,
) -> pd.DataFrame:
    """Measure the PR-AUC decrease after shuffling one prediction-time feature."""
    baseline = average_precision_score(y, model.predict_proba(X)[:, 1])
    rng = np.random.default_rng(config["random_seed"])
    rows = []
    for feature in X.columns:
        shuffled = X.copy()
        decreases = []
        original = X[feature].to_numpy()
        for _ in range(config["permutation_repeats"]):
            shuffled[feature] = rng.permutation(original)
            score = average_precision_score(y, model.predict_proba(shuffled)[:, 1])
            decreases.append(baseline - score)
        rows.append(
            {
                "feature": feature,
                "feature_family": feature_family(feature, config),
                "mean_pr_auc_decrease": float(np.mean(decreases)),
                "standard_deviation": float(np.std(decreases)),
            }
        )
    result = pd.DataFrame(rows).sort_values("mean_pr_auc_decrease", ascending=False)
    result["rank"] = np.arange(1, len(result) + 1)
    return result


# Feature importance, stability, and ablation


def shap_importance(
    model: CatBoostClassifier,
    X: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:
    """Calculate CatBoost SHAP importance on a reproducible validation sample."""
    sample = X.sample(
        n=min(config["shap_sample_size"], len(X)),
        random_state=config["random_seed"],
    )
    pool = Pool(sample, cat_features=config["categorical_features"])
    values = model.get_feature_importance(pool, type="ShapValues")[:, :-1]
    rows = []
    for index, feature in enumerate(X.columns):
        row = {
            "feature": feature,
            "feature_family": feature_family(feature, config),
            "mean_absolute_shap": float(np.abs(values[:, index]).mean()),
            "mean_signed_shap": float(values[:, index].mean()),
            "mean_shap_when_present": "",
            "mean_shap_when_absent": "",
        }
        if feature not in config["categorical_features"]:
            present = sample[feature].to_numpy() == 1
            if present.any():
                row["mean_shap_when_present"] = float(values[present, index].mean())
            if (~present).any():
                row["mean_shap_when_absent"] = float(values[~present, index].mean())
        rows.append(row)
    result = pd.DataFrame(rows).sort_values("mean_absolute_shap", ascending=False)
    result["rank"] = np.arange(1, len(result) + 1)
    return result


def l1_fold_coefficients(
    X: pd.DataFrame,
    y: pd.Series,
    config: dict,
    tokens: list[str],
    C: float,
) -> pd.DataFrame:
    """Refit L1 models in each fold to measure selection stability."""
    cv = StratifiedKFold(
        n_splits=config["cv_folds"],
        shuffle=True,
        random_state=config["random_seed"],
    )
    tables = []
    for fold, (train_index, _) in enumerate(cv.split(X, y), start=1):
        model = logistic_pipeline(config["categorical_features"], tokens, penalty="l1", C=C)
        model.fit(X.iloc[train_index], y.iloc[train_index])
        tables.append(coefficient_table(model, config["categorical_features"], fold))
    return pd.concat(tables, ignore_index=True)


def stability_summary(
    catboost_folds: pd.DataFrame,
    l1_folds: pd.DataFrame,
    feature_count: int,
) -> pd.DataFrame:
    """Summarize fold-to-fold rank and L1-selection stability."""
    tree = catboost_folds.copy()
    tree["rank"] = tree.groupby("fold")["catboost_importance"].rank(
        ascending=False,
        method="average",
    )
    tree_summary = (
        tree.groupby("feature")
        .agg(
            mean_catboost_importance=("catboost_importance", "mean"),
            catboost_importance_std=("catboost_importance", "std"),
            average_rank=("rank", "mean"),
            rank_std=("rank", "std"),
        )
        .reset_index()
    )
    selected = l1_folds.groupby(["fold", "feature"])["selected"].max().reset_index()
    l1_summary = (
        selected.groupby("feature")["selected"]
        .mean()
        .mul(100)
        .rename(
            "l1_selected_fold_percent",
        )
        .reset_index()
    )
    result = tree_summary.merge(l1_summary, on="feature", how="left").fillna(
        {
            "l1_selected_fold_percent": 0,
        }
    )
    relative_rank_std = result["rank_std"].fillna(0) / max(feature_count, 1)
    result["cv_stability"] = np.select(
        [relative_rank_std <= 0.10, relative_rank_std <= 0.25],
        ["stable", "moderately stable"],
        default="unstable",
    )
    return result.sort_values("average_rank")


def ablation_analysis(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_validation: pd.DataFrame,
    y_validation: pd.Series,
    groups: dict[str, list[str]],
    config: dict,
) -> pd.DataFrame:
    """Compare logical feature-family combinations on temporal validation data."""
    rows = []
    for name, features in groups.items():
        categorical = [feature for feature in config["categorical_features"] if feature in features]
        model = catboost_model(config)
        model.fit(
            X_train[features],
            y_train,
            cat_features=categorical,
            eval_set=(X_validation[features], y_validation),
            early_stopping_rounds=30,
        )
        probability = model.predict_proba(X_validation[features])[:, 1]
        rows.append(
            {
                "configuration": name,
                "feature_count": len(features),
                "evaluation_split": "validation",
                **classification_metrics(y_validation, probability),
            }
        )
    return pd.DataFrame(rows)


def semantic_contrasts(
    X: pd.DataFrame,
    y: pd.Series,
    shap: pd.DataFrame,
) -> pd.DataFrame:
    """Keep regulatory distinctions such as negation and illumination visible."""
    names = [
        "underpinning_status_present",
        "underpinning_status_absent",
        "illumination_status_illuminated",
        "illumination_status_non_illuminated",
    ]
    shap_by_feature = shap.set_index("feature")
    rows = []
    for feature in names:
        if feature not in X:
            continue
        present = X[feature].eq(1)
        rows.append(
            {
                "feature": feature,
                "present_count": int(present.sum()),
                "commission_rate_when_present": float(y[present].mean()) if present.any() else "",
                "commission_rate_when_absent": float(y[~present].mean()) if (~present).any() else "",
                "mean_absolute_shap": float(shap_by_feature.loc[feature, "mean_absolute_shap"]),
                "mean_shap_when_present": shap_by_feature.loc[feature, "mean_shap_when_present"],
            }
        )
    return pd.DataFrame(rows)


def final_recommendations(
    audit: pd.DataFrame,
    univariate: pd.DataFrame,
    permutation: pd.DataFrame,
    shap: pd.DataFrame,
    stability: pd.DataFrame,
    ablation: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:
    """Combine four signals into a reviewable keep/drop decision per feature."""
    features = univariate[
        [
            "feature",
            "feature_family",
            "cramers_v",
            "mutual_information",
        ]
    ].copy()
    features = features.merge(
        permutation[
            [
                "feature",
                "mean_pr_auc_decrease",
                "standard_deviation",
                "rank",
            ]
        ].rename(columns={"rank": "permutation_rank"}),
        on="feature",
        how="left",
    )
    features = features.merge(
        shap[
            [
                "feature",
                "mean_absolute_shap",
                "rank",
            ]
        ].rename(columns={"rank": "shap_rank"}),
        on="feature",
        how="left",
    )
    features = features.merge(
        stability[
            [
                "feature",
                "l1_selected_fold_percent",
                "cv_stability",
                "average_rank",
                "rank_std",
            ]
        ],
        on="feature",
        how="left",
    )
    count = len(features)
    # A signal votes for a feature when it ranks in the top quarter, or L1
    # selects it in most training folds. Two votes are needed to consider KEEP.
    features["signal_count"] = (
        features["mutual_information"].rank(ascending=False).le(max(1, count // 4)).astype(int)
        + features["permutation_rank"].le(max(1, count // 4)).astype(int)
        + features["shap_rank"].le(max(1, count // 4)).astype(int)
        + features["l1_selected_fold_percent"].ge(60).astype(int)
    )

    def recommendation(row: pd.Series) -> str:
        """Apply the keep, drop, or investigate rule to one feature."""
        reliable_permutation = (
            row["mean_pr_auc_decrease"] > 0 and row["mean_pr_auc_decrease"] > row["standard_deviation"]
        )
        if (
            row["signal_count"] >= 2
            and row["cv_stability"] != "unstable"
            and row["mean_pr_auc_decrease"] >= 0
            and (reliable_permutation or row["l1_selected_fold_percent"] >= 80)
        ):
            return "KEEP_ENGINEERED" if "__" in row["feature"] else "KEEP"
        if row["signal_count"] >= 2:
            return "DROP_UNSTABLE"
        if row["signal_count"] == 0 and row["mean_pr_auc_decrease"] <= 0:
            return "DROP_LOW_VALUE"
        return "INVESTIGATE"

    features["recommendation"] = features.apply(recommendation, axis=1)
    # Unknown/ambiguous work tokens need human review even when predictive.
    normalization_review = features["feature"].isin(
        config.get("investigate_even_if_predictive", []),
    )
    features.loc[normalization_review, "recommendation"] = "INVESTIGATE"
    ablation_scores = ablation.set_index("configuration")["pr_auc"]
    location_contribution = ablation_scores.get("location_plus_work", np.nan) - ablation_scores.get(
        "proposed_work_only", np.nan
    )
    work_contribution = ablation_scores.get("location_plus_work", np.nan) - ablation_scores.get("location_only", np.nan)
    designation_contribution = ablation_scores.get("full_leakage_safe", np.nan) - ablation_scores.get(
        "location_plus_work", np.nan
    )
    interaction_contribution = ablation_scores.get("full_leakage_safe", np.nan) - ablation_scores.get(
        "location_work_designation", np.nan
    )
    features["ablation_contribution"] = features["feature_family"].map(
        {
            "property_location": location_contribution,
            "historic_designation": designation_contribution,
            "proposed_work": work_contribution,
            "work_interaction": interaction_contribution,
        }
    )
    features["leakage_risk"] = "low"
    features["rationale"] = features.apply(
        lambda row: f"Supported by {row['signal_count']} of 4 ranking/selection signals; {row['cv_stability']} across folds.",  # noqa: E501
        axis=1,
    )
    features.loc[normalization_review, "rationale"] = (
        "Predictive data-quality indicator; review normalization gaps before production use."
    )

    excluded = audit[audit["recommendation"].ne("INCLUDE")].copy()
    if not excluded.empty:
        excluded_rows = pd.DataFrame(
            {
                "feature": excluded["feature"],
                "feature_family": excluded["family"],
                "leakage_risk": excluded["leakage_risk"],
                "recommendation": np.where(
                    excluded["leakage_risk"].eq("high"),
                    "DROP_LEAKAGE",
                    "INVESTIGATE",
                ),
                "rationale": excluded["explanation"],
            }
        )
        features = pd.concat([features, excluded_rows], ignore_index=True, sort=False)
    columns = [
        "feature",
        "feature_family",
        "leakage_risk",
        "cramers_v",
        "mutual_information",
        "l1_selected_fold_percent",
        "mean_pr_auc_decrease",
        "mean_absolute_shap",
        "cv_stability",
        "average_rank",
        "rank_std",
        "ablation_contribution",
        "recommendation",
        "rationale",
    ]
    return features.reindex(columns=columns).sort_values(
        ["recommendation", "mean_absolute_shap"],
        ascending=[True, False],
        na_position="last",
    )


# Results and entry point


def markdown_table(frame: pd.DataFrame) -> str:
    """Format a small DataFrame without adding a table-rendering dependency."""
    values = frame.fillna("").astype(str)
    header = "| " + " | ".join(values.columns) + " |"
    separator = "| " + " | ".join("---" for _ in values.columns) + " |"
    rows = ["| " + " | ".join(row) + " |" for row in values.to_numpy()]
    return "\n".join([header, separator, *rows])


def write_summary(
    output: Path,
    splits: dict[str, pd.DataFrame],
    model_results: pd.DataFrame,
    audit: pd.DataFrame,
    recommendations: pd.DataFrame,
    ablation: pd.DataFrame,
    semantic: pd.DataFrame,
    shap: pd.DataFrame,
    config: dict,
) -> None:
    """Write a concise, data-driven review of the generated outputs."""
    distributions = []
    for name, frame in splits.items():
        counts = frame[config["target"]].value_counts()
        distributions.append(
            f"- {name}: {len(frame):,} rows; {counts.get('COMMISSION', 0):,} Commission "
            f"({counts.get('COMMISSION', 0) / len(frame):.2%})"
        )
    leakage = audit[audit["leakage_risk"].eq("high")][["feature", "explanation"]]
    leakage_lines = [f"- `{row.feature}`: {row.explanation}" for row in leakage.itertuples()]
    top = shap.head(10)["feature"].tolist()
    keep = recommendations[recommendations["recommendation"].isin(["KEEP", "KEEP_ENGINEERED"])]["feature"].tolist()
    model_table = markdown_table(
        model_results[model_results["evaluation"].isin(["validation", "test"])][
            [
                "model",
                "evaluation",
                "pr_auc",
                "roc_auc",
                "f1",
                "precision",
                "recall",
                "balanced_accuracy",
                "brier_score",
            ]
        ].round(4)
    )
    ablation_table = markdown_table(
        ablation[
            [
                "configuration",
                "feature_count",
                "pr_auc",
                "roc_auc",
                "f1",
                "precision",
                "recall",
                "balanced_accuracy",
            ]
        ].round(4)
    )
    semantic_table = markdown_table(semantic.round(4))
    text = f"""# Feature-selection summary

## Target and data

The target is `review_type`, encoded as Commission = 1 and Staff = 0.

{chr(10).join(distributions)}

Five-fold stratified cross-validation is run only inside the 2019–2023 training
set. The existing 2024 validation and 2025 test files remain temporal checks.
The test period was previously inspected during normalization review, so it is
useful for this prototype but is not a pristine final test set.

## Leakage decisions

{chr(10).join(leakage_lines)}

`audit_received_date`, raw work text, raw designation text, and lot remain
investigation fields. They are excluded from the primary experiments. No
`regulation_number` field is present in the modeling CSV; if one is added later,
it must be treated as high risk until its assignment timing is confirmed.

## Model comparison

{model_table}

All classification metrics use a 0.5 threshold. PR-AUC is the primary ranking
metric because Commission reviews are rare. Brier score is included to assess
probability quality. CatBoost uses native categorical fields; logistic models
fit one-hot encoding inside each fold.

## Grouped ablation

{ablation_table}

## Leading and stable predictors

The ten largest mean absolute SHAP associations are:

{chr(10).join(f'- `{name}`' for name in top)}

The rule-based final recommendation keeps a feature when at least two of four
signals place it in the leading group: mutual information, permutation rank,
SHAP rank, and L1 selection in at least 60% of folds. A kept feature must also
avoid the `unstable` label and must not reduce validation PR-AUC when permuted.
It must have permutation importance larger than its repeat variation or L1
selection in at least 80% of folds. Stability is based on CatBoost rank variation:
standard deviation no more than 10% of all feature ranks is `stable`, 10–25% is
`moderately stable`, and greater than 25% is `unstable`.

Recommended features for this prototype:

{chr(10).join(f'- `{name}`' for name in keep) if keep else '- No feature met the automatic keep rule; review INVESTIGATE rows.'}

## Semantic contrasts

{semantic_table}

Underpinning presence/absence and illuminated/non-illuminated distinctions stay
as separate indicators. Their association can differ, so they must not be
collapsed into a single semantic category.

## Limitations and next checks

- Commission examples remain scarce, so precision and recall can move noticeably
  between time periods.
- The 0.5 classification threshold has high precision and low recall. Threshold
  selection should be a separate decision based on how the application will use
  the predicted likelihood.
- Borough/block can capture real geographic context and property memorization;
  review its temporal stability and unseen-block performance before production.
- Master-plan applicability and detailed building attributes are unavailable in
  the current prediction-time feature contract.
- Raw applicant work text was retained for audit but not modeled. A later
  diagnostic can compare a simple text baseline with the normalized tokens
  without changing the production feature contract.
- The first production experiment should retain the explicit normalized work
  tokens and designation flags, then revisit INVESTIGATE features one family at
  a time.

Feature importance and SHAP values indicate predictive association, not causal effects.
"""  # noqa: E501
    (output / "feature_selection_summary.md").write_text(text)


def run(config_path: Path = DEFAULT_CONFIG) -> None:
    """Reproduce the feature recommendations and one readable review summary."""
    config = load_config(config_path)
    output = config["output_directory"]
    output.mkdir(parents=True, exist_ok=True)
    splits = load_splits(config)
    audit = audit_features(splits["train"], config)

    # Learn work-token columns from training only; keep the later years for evaluation.
    X_train, tokens = expand_features(splits["train"], config)
    X_validation, _ = expand_features(splits["validation"], config, tokens)
    X_test, _ = expand_features(splits["test"], config, tokens)
    y_train = encode_target(splits["train"][config["target"]], config["positive_label"])
    y_validation = encode_target(splits["validation"][config["target"]], config["positive_label"])
    y_test = encode_target(splits["test"][config["target"]], config["positive_label"])

    univariate = univariate_analysis(X_train, y_train, config)
    cv = StratifiedKFold(
        n_splits=config["cv_folds"],
        shuffle=True,
        random_state=config["random_seed"],
    )
    results = []

    dummy = DummyClassifier(strategy="prior").fit(X_train, y_train)
    results.extend(
        [
            heldout_result_row("dummy_prior", "validation", y_validation, dummy.predict_proba(X_validation)[:, 1]),
            heldout_result_row("dummy_prior", "test", y_test, dummy.predict_proba(X_test)[:, 1]),
        ]
    )

    standard = logistic_pipeline(config["categorical_features"], tokens)
    standard_cv = cross_validate(standard, X_train, y_train, cv=cv, scoring=SCORING, n_jobs=-1)
    results.append(cv_result_row("logistic_l2", standard_cv))
    standard.fit(X_train, y_train)
    standard_validation = standard.predict_proba(X_validation)[:, 1]
    results.extend(
        [
            heldout_result_row("logistic_l2", "validation", y_validation, standard_validation),
            heldout_result_row("logistic_l2", "test", y_test, standard.predict_proba(X_test)[:, 1]),
        ]
    )

    l1_search = GridSearchCV(
        logistic_pipeline(config["categorical_features"], tokens, penalty="l1"),
        {"model__C": [0.01, 0.1, 1.0]},
        scoring="average_precision",
        cv=cv,
        n_jobs=-1,
        refit=True,
    ).fit(X_train, y_train)
    best_C = float(l1_search.best_params_["model__C"])
    l1 = logistic_pipeline(config["categorical_features"], tokens, penalty="l1", C=best_C)
    l1_cv = cross_validate(l1, X_train, y_train, cv=cv, scoring=SCORING, n_jobs=-1)
    results.append(cv_result_row("logistic_l1", l1_cv))
    l1.fit(X_train, y_train)
    l1_validation = l1.predict_proba(X_validation)[:, 1]
    results.extend(
        [
            heldout_result_row("logistic_l1", "validation", y_validation, l1_validation),
            heldout_result_row("logistic_l1", "test", y_test, l1.predict_proba(X_test)[:, 1]),
        ]
    )
    l1_folds = l1_fold_coefficients(X_train, y_train, config, tokens, best_C)

    cat_cv, cat_folds = catboost_cross_validation(X_train, y_train, config)
    results.append(cat_cv)
    catboost = catboost_model(config)
    catboost.fit(
        X_train,
        y_train,
        cat_features=config["categorical_features"],
        eval_set=(X_validation, y_validation),
        early_stopping_rounds=30,
    )
    cat_validation = catboost.predict_proba(X_validation)[:, 1]
    results.extend(
        [
            heldout_result_row("catboost", "validation", y_validation, cat_validation),
            heldout_result_row("catboost", "test", y_test, catboost.predict_proba(X_test)[:, 1]),
        ]
    )
    model_results = pd.DataFrame(results)

    # These analyses feed the recommendation rule; only its final table is saved.
    permutation = permutation_importance(catboost, X_validation, y_validation, config)
    shap = shap_importance(catboost, X_validation, config)
    stability = stability_summary(cat_folds, l1_folds, X_train.shape[1])
    groups = feature_groups(tokens, config)
    ablation = ablation_analysis(
        X_train,
        y_train,
        X_validation,
        y_validation,
        groups,
        config,
    )
    semantic = semantic_contrasts(X_validation, y_validation, shap)
    recommendations = final_recommendations(
        audit,
        univariate,
        permutation,
        shap,
        stability,
        ablation,
        config,
    )
    recommendations.to_csv(output / "final_feature_recommendations.csv", index=False)
    write_summary(
        output,
        splits,
        model_results,
        audit,
        recommendations,
        ablation,
        semantic,
        shap,
        config,
    )
    print(f"Feature-selection results: {output}")


def arguments() -> argparse.Namespace:
    """Read the feature-selection configuration path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


if __name__ == "__main__":
    run(arguments().config)
