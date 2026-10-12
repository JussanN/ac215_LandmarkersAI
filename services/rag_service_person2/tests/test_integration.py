"""Contract checks with fake producers; no model, credentials, or network used."""
from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from landmarkers_rag import integration


def producer_result(**changes):
    result = {
        "commission_probability": 0.08,
        "predicted_pathway": "COMMISSION_RISK",
        "threshold": 0.031401348693088534,
        "operating_mode": "BALANCED",
        "operating_mode_definition": "Prototype operating policy",
        "model_version": "prototype-2025-v1",
        "feature_schema_version": "1.0.0",
        "model_status": "PROTOTYPE",
    }
    return result | changes


def test_adapter_preserves_producer_threshold_and_probability():
    original = producer_result()
    validated = integration.prediction_from_person1(original)
    assert validated.predicted_pathway == "COMMISSION_RISK"
    assert validated.threshold == original["threshold"]
    assert validated.commission_probability == 0.08
    assert validated.shap_factors == []
    assert "shap_factors" not in original


def test_adapter_requires_missing_metadata_instead_of_guessing():
    result = producer_result()
    del result["threshold"]
    with pytest.raises(ValidationError, match="threshold"):
        integration.prediction_from_person1(result)


def test_adapter_rejects_label_not_based_on_actual_threshold():
    with pytest.raises(ValidationError, match="disagrees"):
        integration.prediction_from_person1(producer_result(predicted_pathway="STAFF"))


def test_adapter_accepts_explicit_local_shap_and_rejects_conflicting_sources():
    factor = {"feature": "work_window", "value": 1, "contribution": 0.2}
    prediction = integration.prediction_from_person1(producer_result(), [factor])
    assert prediction.shap_factors[0].scale == "raw_margin"
    with pytest.raises(ValueError, match="not both"):
        integration.prediction_from_person1(producer_result(shap_factors=[]), [factor])


def prepare_fake_checkout(tmp_path: Path):
    repo = tmp_path / "team"
    for file in ("data/preparation/prepare_proposal.py", "modeling/predictor.py"):
        path = repo / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Dummy producer source for path checks\n")
    bundle = repo / "artifacts/model"
    bundle.mkdir(parents=True)
    for name in ("model.cbm", "calibrator.pkl", "model_metadata.json", "feature_schema.json",
                 "thresholds.json", "prototype_config.json"):
        (bundle / name).write_text("fixture")
    return repo, bundle


def test_missing_checkout_has_actionable_error(tmp_path):
    with pytest.raises(integration.IntegrationError, match="context ZIP excludes"):
        integration.create_prediction(tmp_path, Path("missing"), "Address", "Window work")


def test_missing_model_does_not_train_or_fabricate(tmp_path):
    repo, bundle = prepare_fake_checkout(tmp_path)
    (bundle / "model.cbm").unlink()
    with pytest.raises(integration.IntegrationError, match="do not retrain as a fallback"):
        integration.create_prediction(repo, bundle, "Address", "Window work")


def test_helper_calls_actual_preparer_and_predictor_without_normalization(tmp_path, monkeypatch):
    repo, bundle = prepare_fake_checkout(tmp_path)
    calls = {}
    model_inputs = {"feature_work_tokens": "PREPARED_BY_PERSON1"}

    def prepare(address, work):
        calls["prepare"] = (address, work)
        return {"model_inputs": model_inputs, "property": {"bbl": None}, "warnings": ["No building match"]}

    class FakePredictor:
        def __init__(self, path):
            calls["bundle"] = path

        def predict(self, inputs, operating_mode=None):
            calls["prediction"] = (inputs, operating_mode)
            return producer_result()

    def fake_import(name):
        if name == "data.preparation.prepare_proposal":
            return SimpleNamespace(prepare_proposal=prepare)
        if name == "modeling.predictor":
            return SimpleNamespace(PathwayPredictor=FakePredictor)
        raise AssertionError(f"Unexpected import: {name}")

    monkeypatch.setattr(integration.importlib, "import_module", fake_import)
    before = list(sys.path)
    result = integration.create_prediction(repo, Path("artifacts/model"), "Some address", "Window work", "BALANCED")
    assert calls["prepare"] == ("Some address", "Window work")
    assert calls["prediction"] == (model_inputs, "BALANCED")
    assert calls["bundle"] == bundle
    assert result["prediction"]["commission_probability"] == 0.08
    assert result["property_context"]["prepared_proposal"]["property"]["bbl"] is None
    assert "model_inputs" not in result["property_context"]["prepared_proposal"]
    assert result["query"] == "Proposed work at Some address: Window work"
    assert sys.path == before


def test_producer_failure_is_not_replaced_with_prediction(tmp_path, monkeypatch):
    repo, bundle = prepare_fake_checkout(tmp_path)

    def fail(address, work):
        raise RuntimeError("GeoSearch timed out")

    monkeypatch.setattr(
        integration.importlib, "import_module",
        lambda name: SimpleNamespace(prepare_proposal=fail),
    )
    with pytest.raises(integration.IntegrationError, match="no prediction was substituted.*GeoSearch timed out"):
        integration.create_prediction(repo, bundle, "Address", "Window work")


def test_local_shap_uses_only_selected_categorical_features(monkeypatch):
    class FakeFrame:
        columns = ["feature_borough", "work_window"]
        iloc = {(0, 0): "MANHATTAN", (0, 1): 1}

    frame = FakeFrame()
    calls = {}

    def pool(data, cat_features):
        calls["pool"] = (data, cat_features)
        return "pool"

    def importance(data, type):
        assert (data, type) == ("pool", "ShapValues")
        return [[-0.1, 0.4, -3.0]]

    predictor = SimpleNamespace(
        transformer=SimpleNamespace(
            categorical_features=["feature_borough", "feature_is_scenic_landmark"],
            transform_application=lambda _: frame,
        ),
        model=SimpleNamespace(get_feature_importance=importance),
    )
    monkeypatch.setitem(sys.modules, "catboost", SimpleNamespace(Pool=pool))
    factors, metadata = integration._local_shap(predictor, {})
    assert calls["pool"] == (frame, ["feature_borough"])
    assert [factor["feature"] for factor in factors] == ["work_window", "feature_borough"]
    assert factors[0]["contribution"] == 0.4
    assert all(factor["scale"] == "raw_margin" for factor in factors)
    assert metadata["baseline_raw_margin"] == -3.0
    assert metadata["reconstructed_raw_margin"] == pytest.approx(-2.7)
    assert metadata["truncated"] is False


def test_nonfinite_context_rejected():
    with pytest.raises(integration.IntegrationError, match="non-JSON"):
        integration._json_native({"value": float("nan")})


def test_repository_imports_rejects_cached_foreign_modules(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "modeling", SimpleNamespace(__file__="/unrelated/modeling/__init__.py"))
    with pytest.raises(integration.IntegrationError, match="fresh process"):
        with integration._repository_imports(tmp_path):
            pytest.fail("Should not reach imports")
