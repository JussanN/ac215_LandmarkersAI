"""Focused checks for temporal training, packaging, and inference."""

import json
import pickle

import numpy as np
import pandas as pd
import pytest
from catboost import CatBoostClassifier

from modeling.calibration import (
    ProbabilityCalibrator,
    threshold_for_recall,
    threshold_metrics,
)
from modeling.model_features import ModelFeatureTransformer
from modeling.predictor import PathwayPredictor
from modeling.train_pathway_model import (
    describe_operating_mode,
    geographic_robustness,
    load_config,
    load_feature_sets,
    seen_group,
    validate_temporal_data,
)


CATEGORICAL = [
    "feature_borough",
    "feature_borough_block",
    "feature_is_individual_landmark",
    "feature_is_historic_district",
    "feature_is_scenic_landmark",
]


def model_frame(tokens=("work_interior", "work_signage")):
    """Build a small labeled DataFrame for model tests."""
    rows = []
    for index in range(8):
        rows.append(
            {
                "review_type": "COMMISSION" if index in {2, 5, 7} else "STAFF",
                "feature_work_tokens": tokens[index % len(tokens)],
                "feature_borough": "MANHATTAN" if index < 4 else "BROOKLYN",
                "feature_borough_block": f"{'MANHATTAN' if index < 4 else 'BROOKLYN'}:{index + 1}",
                "feature_is_individual_landmark": "True" if index % 2 else "False",
                "feature_is_historic_district": "False" if index % 2 else "True",
                "feature_is_scenic_landmark": "False",
                "audit_docket": f"D{index}",
                "audit_received_date": "2023-06-01",
            }
        )
    return pd.DataFrame(rows)


def temporal_config():
    """Provide fixed time periods and target settings for tests."""
    return {
        "target": "review_type",
        "positive_label": "COMMISSION",
        "date_column": "audit_received_date",
        "periods": {
            "train": ["2019-01-01", "2024-01-01"],
            "validation": ["2024-01-01", "2025-01-01"],
            "development_test": ["2025-01-01", "2026-01-01"],
        },
    }


def test_temporal_periods_and_dockets_are_disjoint():
    """Check time boundaries and duplicate dockets across splits."""
    data = {}
    for split, date, docket in (
        ("train", "2023-12-31", "A"),
        ("validation", "2024-06-01", "B"),
        ("development_test", "2025-06-01", "C"),
    ):
        data[split] = pd.DataFrame({"audit_received_date": [date], "audit_docket": [docket]})
    validate_temporal_data(data, temporal_config())

    data["validation"].loc[0, "audit_received_date"] = "2025-01-01"
    with pytest.raises(ValueError, match="outside"):
        validate_temporal_data(data, temporal_config())

    data["validation"].loc[0, "audit_received_date"] = "2024-06-01"
    data["validation"].loc[0, "audit_docket"] = "A"
    with pytest.raises(ValueError, match="more than one"):
        validate_temporal_data(data, temporal_config())


def test_feature_sets_use_only_approved_prediction_time_features(tmp_path):
    """Check that compact features come from approved prediction-time fields."""
    recommendations = tmp_path / "recommendations.csv"
    pd.DataFrame(
        {
            "feature": [*CATEGORICAL, "work_interior", "work_signage", "review_type"],
            "recommendation": [
                "KEEP",
                "KEEP",
                "KEEP",
                "KEEP",
                "DROP_LOW_VALUE",
                "KEEP",
                "INVESTIGATE",
                "DROP_LEAKAGE",
            ],
        }
    ).to_csv(recommendations, index=False)
    config = {
        "categorical_features": CATEGORICAL,
        "work_token_column": "feature_work_tokens",
        "feature_schema_version": "test",
        "feature_recommendations": recommendations,
        "excluded_leakage_features": [
            "review_type",
            "audit_docket",
            "audit_received_date",
            "audit_decision_date",
            "audit_regulation_type",
            "regulation_number",
        ],
    }
    full, compact = load_feature_sets(model_frame(), config)
    assert set(full.model_features) == set(CATEGORICAL + ["work_interior", "work_signage"])
    assert compact.model_features == CATEGORICAL[:4] + ["work_interior"]
    assert not set(config["excluded_leakage_features"]) & set(full.model_features)
    assert "work_signage" not in compact.model_features


def test_calibration_and_thresholds_use_validation_only():
    """Check validation-only calibration and recall-based threshold choice."""
    raw = np.array([0.01, 0.10, 0.30, 0.80])
    target = np.array([0, 0, 1, 1])
    with pytest.raises(ValueError, match="validation"):
        ProbabilityCalibrator("sigmoid").fit(raw, target, source_split="development_test")
    calibrated = (
        ProbabilityCalibrator("sigmoid")
        .fit(
            raw,
            target,
            source_split="validation",
        )
        .predict(raw)
    )
    assert np.all((calibrated >= 0) & (calibrated <= 1))

    threshold = threshold_for_recall(target, raw, 1.0)
    metrics = threshold_metrics(target, raw, threshold)
    assert metrics["commission_recall"] == 1.0
    assert metrics["false_negative_count"] == 0


def test_balanced_policy_is_explicit():
    """Check the default policy metadata."""
    config = load_config()
    values = {
        "threshold": 0.03,
        "commission_recall": 0.65,
        "commission_precision": 0.12,
        "commission_risk_rate": 0.08,
    }
    balanced = describe_operating_mode("BALANCED", values, config)
    assert balanced["name"] == "BALANCED"
    assert balanced["threshold"] == values["threshold"]
    assert balanced["validation_period"] == "2024"
    assert balanced["flag_rate"] == values["commission_risk_rate"]
    assert balanced["definition"]
    assert balanced["selection_rationale"]


def test_seen_groups_and_unavailable_bbl_are_explicit():
    """Check seen-block labels and unavailable BBL reporting."""
    assert seen_group(pd.Series(["A", "C"]), pd.Series(["A", "B"])).tolist() == [
        "SEEN",
        "UNSEEN",
    ]
    train = model_frame().iloc[:4].copy()
    validation = model_frame().iloc[4:6].copy()
    test = model_frame().iloc[6:].copy()
    data = {"train": train, "validation": validation, "development_test": test}
    target = {
        "validation": validation["review_type"].eq("COMMISSION").astype(int),
        "development_test": test["review_type"].eq("COMMISSION").astype(int),
    }
    probability = {
        "validation": np.array([0.1, 0.8]),
        "development_test": np.array([0.2, 0.9]),
    }
    result = geographic_robustness(
        data,
        target,
        probability,
        0.5,
        {"minimum_subgroup_positives": 1},
    )
    assert set(result[result["dimension"].eq("borough_block")]["group"]) == {"SEEN", "UNSEEN"}
    bbl = result[result["dimension"].eq("BBL")].iloc[0]
    assert bbl["group"] == "UNAVAILABLE"
    assert "does not contain BBL" in bbl["note"]


def make_bundle(tmp_path):
    """Create a small saved model bundle for predictor tests."""
    frame = model_frame()
    features = CATEGORICAL + ["work_interior", "work_signage"]
    transformer = ModelFeatureTransformer.from_training_data(
        frame,
        CATEGORICAL,
        "feature_work_tokens",
        features,
        "test-schema",
    )
    X = transformer.transform_frame(frame)
    target = frame["review_type"].eq("COMMISSION").astype(int)
    model = CatBoostClassifier(
        iterations=12,
        depth=2,
        random_seed=42,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(X, target, cat_features=CATEGORICAL)
    raw = model.predict_proba(X)[:, 1]
    calibrator = ProbabilityCalibrator("raw").fit(raw, target, source_split="validation")

    model.save_model(str(tmp_path / "model.cbm"))
    with (tmp_path / "calibrator.pkl").open("wb") as file:
        pickle.dump(calibrator, file)
    (tmp_path / "feature_schema.json").write_text(json.dumps(transformer.to_dict()))
    (tmp_path / "model_metadata.json").write_text(
        json.dumps(
            {
                "model_version": "test-model",
                "feature_schema_version": "test-schema",
                "calibration_method": "raw",
                "default_operating_mode": "BALANCED",
                "model_status": "LOCAL",
            }
        )
    )
    (tmp_path / "thresholds.json").write_text(
        json.dumps(
            {
                "default_mode": "BALANCED",
                "selection_split": "validation",
                "operating_modes": {
                    "BALANCED": {
                        "name": "BALANCED",
                        "threshold": 0.4,
                        "validation_period": "2024",
                        "commission_recall": 0.65,
                        "commission_precision": 0.20,
                        "flag_rate": 0.10,
                        "definition": "Test policy balancing recall and review workload.",
                        "selection_rationale": "Test default.",
                    }
                },
            }
        )
    )
    return transformer, frame.iloc[0][transformer.required_inputs].to_dict()


def test_training_inference_parity_and_bundle_round_trip(tmp_path):
    """Check saved-bundle loading and training-to-inference feature parity."""
    transformer, application = make_bundle(tmp_path)
    expected = transformer.transform_frame(pd.DataFrame([application])).reset_index(drop=True)
    actual = transformer.transform_application(application).reset_index(drop=True)
    pd.testing.assert_frame_equal(expected, actual)

    predictor = PathwayPredictor(tmp_path)
    first = predictor.predict(application)
    assert first == predictor.predict(application)
    assert 0 <= first["commission_probability"] <= 1
    assert first["model_version"] == "test-model"
    assert first["model_status"] == "LOCAL"
    assert first["operating_mode_definition"] == "Test policy balancing recall and review workload."
    assert first["predicted_pathway"] in {"STAFF", "COMMISSION_RISK"}
    assert first["threshold"] == predictor.operating_mode_metadata()["threshold"]

    reloaded = PathwayPredictor(tmp_path)
    assert reloaded.operating_mode_metadata() == predictor.operating_mode_metadata()
    assert reloaded.predict(application) == first

    unseen_block = {**application, "feature_borough_block": "MANHATTAN:99999"}
    assert 0 <= predictor.predict(unseen_block)["commission_probability"] <= 1


def test_inference_rejects_incompatible_inputs(tmp_path):
    """Check predictor rejection of bad inputs and mismatched schemas."""
    _, application = make_bundle(tmp_path)
    predictor = PathwayPredictor(tmp_path)
    missing = dict(application)
    missing.pop("feature_borough")
    with pytest.raises(ValueError, match="Missing required"):
        predictor.predict(missing)
    with pytest.raises(ValueError, match="Unexpected"):
        predictor.predict({**application, "review_type": "STAFF"})
    with pytest.raises(ValueError, match="Unsupported value"):
        predictor.predict({**application, "feature_borough": "ATLANTIS"})
    with pytest.raises(ValueError, match="BOROUGH:BLOCK"):
        predictor.predict({**application, "feature_borough_block": "MANHATTAN"})
    with pytest.raises(ValueError, match="incompatible with schema"):
        predictor.predict({**application, "feature_work_tokens": "new_unknown_token"})
    with pytest.raises(ValueError, match="at least one token"):
        predictor.predict({**application, "feature_work_tokens": ""})

    metadata_path = tmp_path / "model_metadata.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["feature_schema_version"] = "different-schema"
    metadata_path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="versions do not match"):
        PathwayPredictor(tmp_path)
