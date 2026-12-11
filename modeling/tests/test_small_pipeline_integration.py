"""Run the core modeling and feature-selection stages on tiny temporal data."""

import json
from pathlib import Path
import numpy as np
import pandas as pd

from modeling import feature_selection as selection
from modeling import train_pathway_model as training
from modeling.model_features import ModelFeatureTransformer, expand_features


CATEGORIES = [
    "feature_borough",
    "feature_borough_block",
    "feature_is_individual_landmark",
    "feature_is_historic_district",
    "feature_is_scenic_landmark",
]


def frame(size, year):
    return pd.DataFrame(
        [
            {
                "review_type": "COMMISSION" if index % 3 == 0 else "STAFF",
                "feature_work_tokens": "work_windows_doors; actions_replace" if index % 3 == 0 else "work_interior",
                "feature_borough": "MANHATTAN" if index % 2 else "BROOKLYN",
                "feature_borough_block": f"{'MANHATTAN' if index % 2 else 'BROOKLYN'}:{index % 4 + 1}",
                "feature_is_individual_landmark": "False",
                "feature_is_historic_district": "True" if index % 2 else "False",
                "feature_is_scenic_landmark": "False",
                "audit_docket": f"{year}-{index}",
                "audit_received_date": f"{year}-06-01",
                "audit_worktypes": "WINDOW REPLACEMENT" if index % 3 == 0 else "INTERIOR ALTERATIONS",
                "audit_regulation_type": (
                    "Certificate of Appropriateness" if index % 3 == 0 else "Certificate of No Effect"
                ),
            }
            for index in range(size)
        ]
    )


def test_small_temporal_training_and_calibration():
    data = {"train": frame(36, 2023), "validation": frame(18, 2024), "development_test": frame(18, 2025)}
    config = training.load_config()
    config["catboost_search"] = [{"iterations": 12, "depth": 2, "learning_rate": 0.1, "l2_leaf_reg": 3}]
    config["early_stopping_rounds"] = 5
    config["calibration_methods"] = ["raw", "sigmoid"]
    config["calibration_folds"] = 2
    config["calibration_bins"] = 3
    transformer = ModelFeatureTransformer.from_training_data(
        data["train"],
        CATEGORIES,
        "feature_work_tokens",
        CATEGORIES + ["work_windows_doors", "actions_replace", "work_interior"],
        "test-schema",
    )
    target = {name: training.encode_target(values, config) for name, values in data.items()}
    training.validate_temporal_data(data, config)
    baseline = training.train_logistic(data, target, transformer, config)
    full = training.train_catboost("catboost_full", "full", data, target, transformer, config)
    compact = training.train_catboost("catboost_compact", "compact", data, target, transformer, config)
    candidates = [baseline, full, compact]
    for candidate in candidates:
        rows = training.calibrate_candidate(candidate, target, config)
        assert {row["split"] for row in rows} == {"validation_oof", "development_test"}
        modes = training.choose_operating_modes(candidate, target, config)
        assert modes["BALANCED"]["validation_period"] == "2024"
    comparison = training.model_comparison(candidates, target, config)
    selected = training.choose_production_candidate(candidates, comparison, config)
    assert selected.name == "catboost_compact"
    assert np.isfinite(comparison["development_test_pr_auc"]).all()


def test_feature_analysis_retains_work_signal_and_leakage_review():
    training_frame = frame(36, 2023)
    validation_frame = frame(18, 2024)
    config = selection.load_config()
    config["cv_folds"] = 2
    config["catboost"] = {"iterations": 12, "depth": 2, "learning_rate": 0.1}
    config["permutation_repeats"] = 1
    config["shap_sample_size"] = 12
    X_train, tokens = expand_features(training_frame, config)
    X_validation, _ = expand_features(validation_frame, config, tokens)
    y_train = selection.encode_target(training_frame["review_type"])
    y_validation = selection.encode_target(validation_frame["review_type"])
    univariate = selection.univariate_analysis(X_train, y_train, config)
    result, folds = selection.catboost_cross_validation(X_train, y_train, config)
    assert result["pr_auc"] > 0
    assert folds["fold"].nunique() == 2
    model = selection.catboost_model(config)
    model.fit(X_train, y_train, cat_features=CATEGORIES)
    permutation = selection.permutation_importance(model, X_validation, y_validation, config)
    shap = selection.shap_importance(model, X_validation, config)
    ablation = selection.ablation_analysis(
        X_train,
        y_train,
        X_validation,
        y_validation,
        {
            "location_only": CATEGORIES[:2],
            "proposed_work_only": tokens,
            "location_plus_work": CATEGORIES[:2] + tokens,
            "location_work_designation": CATEGORIES + tokens,
            "full_leakage_safe": CATEGORIES + tokens,
        },
        config,
    )
    l1 = pd.DataFrame(
        {
            "fold": [1] * len(X_train.columns) + [2] * len(X_train.columns),
            "feature": list(X_train.columns) * 2,
            "selected": [True] * (2 * len(X_train.columns)),
        }
    )
    stability = selection.stability_summary(folds, l1, len(X_train.columns))
    recommendations = selection.final_recommendations(
        selection.audit_features(training_frame, config),
        univariate,
        permutation,
        shap,
        stability,
        ablation,
        config,
    )
    assert "review_type" in recommendations["feature"].values
    assert recommendations.set_index("feature").loc["review_type", "recommendation"] == "DROP_LEAKAGE"
    assert "work_windows_doors" in recommendations["feature"].values
    assert selection.semantic_contrasts(X_validation, y_validation, shap).empty


def test_end_to_end_training_writes_a_loadable_bundle(monkeypatch, tmp_path):
    data_dir = tmp_path / "modeling-data"
    data_dir.mkdir()
    for split, year in (("train", 2023), ("validation", 2024), ("test", 2025)):
        frame(36 if split == "train" else 18, year).to_csv(data_dir / f"{split}.csv", index=False)
    recommendations = tmp_path / "recommendations.csv"
    pd.DataFrame(
        {
            "feature": CATEGORIES + ["work_windows_doors", "actions_replace", "work_interior"],
            "recommendation": ["KEEP"] * 8,
        }
    ).to_csv(recommendations, index=False)
    config = json.loads(training.DEFAULT_CONFIG.read_text())
    config["data_directory"] = str(data_dir)
    config["feature_recommendations"] = str(recommendations)
    config["evaluation_directory"] = str(tmp_path / "evaluation")
    config["model_directory"] = str(tmp_path / "bundle")
    config["catboost_search"] = [{"iterations": 12, "depth": 2, "learning_rate": 0.1, "l2_leaf_reg": 3}]
    config["early_stopping_rounds"] = 5
    config["calibration_methods"] = ["raw", "sigmoid"]
    config["calibration_folds"] = 2
    config["calibration_bins"] = 3
    config["threshold_grid"]["steps"] = 11
    config["minimum_subgroup_positives"] = 1
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))
    monkeypatch.setenv("WANDB_MODE", "disabled")

    class LocalArtifact:
        def __init__(self, **kwargs):
            self.name = kwargs["name"]

        def add_dir(self, directory):
            assert (Path(directory) / "model.cbm").is_file()

    monkeypatch.setattr(training.wandb, "Artifact", LocalArtifact)
    bundle = training.run_all(config_path, allow_legacy_input=True)
    assert (bundle / "model.cbm").is_file()
    assert (bundle / "evaluation_summary.json").is_file()
    assert (tmp_path / "evaluation/model_comparison.csv").is_file()
