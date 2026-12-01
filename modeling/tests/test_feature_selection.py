"""Small checks for the reusable feature-selection helpers."""

import pandas as pd
import pytest

from modeling.feature_selection import (
    audit_features,
    classification_metrics,
    encode_target,
    feature_groups,
    load_config,
    original_feature_name,
    stability_summary,
)
from modeling.model_features import expand_features


@pytest.fixture
def config():
    """Provide the feature-selection settings for focused checks."""
    return load_config()


def test_leakage_audit_excludes_target_and_regulation_type(config):
    """Check that target and outcome fields are marked as leakage."""
    frame = pd.DataFrame(
        {
            "review_type": ["STAFF", "COMMISSION"],
            "audit_regulation_type": ["Certificate of No Effect", "Certificate of Appropriateness"],
            "feature_borough": ["MANHATTAN", "BROOKLYN"],
        }
    )
    audit = audit_features(frame, config).set_index("feature")
    assert audit.loc["review_type", "leakage_risk"] == "high"
    assert audit.loc["audit_regulation_type", "recommendation"] == "EXCLUDE"
    assert audit.loc["feature_borough", "recommendation"] == "INCLUDE"


def test_feature_groups_keep_interactions_separate(config):
    """Check that ablation groups keep interaction tokens separate."""
    groups = feature_groups(["work_signage", "work_signage__historic"], config)
    assert groups["proposed_work_only"] == ["work_signage", "work_signage__historic"]
    assert "work_signage__historic" not in groups["location_work_designation"]
    assert groups["full_leakage_safe"] == config["categorical_features"] + [
        "work_signage",
        "work_signage__historic",
    ]


def test_metrics_use_commission_as_positive_class():
    """Check that metrics treat Commission as the positive class."""
    result = classification_metrics(pd.Series([0, 0, 1, 1]), [0.1, 0.2, 0.8, 0.9])
    assert result["precision"] == 1
    assert result["recall"] == 1
    assert result["pr_auc"] == 1


def test_target_encoding_rejects_unknown_labels():
    """Check binary target encoding and unsupported-label rejection."""
    assert encode_target(pd.Series(["STAFF", "COMMISSION"])).tolist() == [0, 1]
    with pytest.raises(ValueError):
        encode_target(pd.Series(["STAFF", "UNKNOWN"]))


def test_missing_categories_and_unknown_tokens_are_safe(config):
    """Check missing categories and unseen work tokens in feature expansion."""
    frame = pd.DataFrame(
        {
            "feature_borough": [""],
            "feature_borough_block": [""],
            "feature_is_individual_landmark": [""],
            "feature_is_historic_district": [""],
            "feature_is_scenic_landmark": [""],
            "feature_work_tokens": ["known_token; new_token"],
        }
    )
    features, tokens = expand_features(frame, config, ["known_token"])
    assert tokens == ["known_token"]
    assert features.loc[0, "feature_borough"] == "UNKNOWN"
    assert features.loc[0, "known_token"] == 1
    assert "new_token" not in features


def test_one_hot_names_aggregate_to_original_features():
    """Check encoded logistic names map back to source features."""
    categorical = ["feature_borough", "feature_borough_block"]
    assert original_feature_name("categorical__feature_borough_BROOKLYN", categorical) == "feature_borough"
    assert (
        original_feature_name("categorical__feature_borough_block_MANHATTAN:1", categorical) == "feature_borough_block"
    )
    assert original_feature_name("work__underpinning_status_present", categorical) == "underpinning_status_present"


def test_stability_uses_fold_ranks_and_l1_selection():
    """Check fold ranks and L1 selection contribute to stability."""
    tree = pd.DataFrame(
        {
            "fold": [1, 1, 2, 2],
            "feature": ["a", "b", "a", "b"],
            "catboost_importance": [2.0, 1.0, 2.1, 0.9],
        }
    )
    l1 = pd.DataFrame(
        {
            "fold": [1, 1, 2, 2],
            "feature": ["a", "b", "a", "b"],
            "selected": [True, False, True, True],
        }
    )
    result = stability_summary(tree, l1, 2).set_index("feature")
    assert result.loc["a", "cv_stability"] == "stable"
    assert result.loc["a", "l1_selected_fold_percent"] == 100
