"""Load a packaged pathway model and return calibrated Commission probabilities."""

from __future__ import annotations

import json
import pickle
from pathlib import Path

from catboost import CatBoostClassifier

from .model_features import ModelFeatureTransformer


class PathwayPredictor:
    """Deterministic inference over prepared proposal model inputs."""

    def __init__(self, bundle_directory: Path):
        """Load and check every part of a saved prediction bundle."""
        self.bundle_directory = Path(bundle_directory)
        required = {
            "model.cbm", "calibrator.pkl", "model_metadata.json",
            "feature_schema.json", "thresholds.json", "prototype_config.json",
        }
        missing = sorted(
            name for name in required if not (self.bundle_directory / name).exists()
        )
        if missing:
            raise ValueError(f"Model bundle is incomplete: {missing}")
        self.metadata = json.loads(
            (self.bundle_directory / "model_metadata.json").read_text()
        )
        self.prototype = json.loads(
            (self.bundle_directory / "prototype_config.json").read_text()
        )
        if self.prototype["model_bundle_version"] != self.metadata["model_version"]:
            raise ValueError("Prototype configuration and model versions do not match")
        schema = json.loads((self.bundle_directory / "feature_schema.json").read_text())
        self.transformer = ModelFeatureTransformer.from_dict(schema)
        if self.metadata["feature_schema_version"] != self.transformer.schema_version:
            raise ValueError("Model and feature-schema versions do not match")
        self.thresholds = json.loads(
            (self.bundle_directory / "thresholds.json").read_text()
        )
        self.operating_modes = self.thresholds["operating_modes"]
        required_mode_fields = {
            "name", "threshold", "validation_period", "commission_recall",
            "commission_precision", "flag_rate", "definition", "selection_rationale",
        }
        for name, values in self.operating_modes.items():
            missing_mode_fields = sorted(required_mode_fields - set(values))
            if missing_mode_fields:
                raise ValueError(
                    f"Operating mode {name} is missing metadata: {missing_mode_fields}"
                )
            if values["name"] != name:
                raise ValueError(f"Operating mode name does not match its key: {name}")
        default_mode = self.thresholds["default_mode"]
        if default_mode != self.metadata["default_operating_mode"]:
            raise ValueError("Default operating mode does not match model metadata")
        if self.metadata.get("model_status") != self.prototype.get("model_status"):
            raise ValueError("Prototype configuration and model status do not match")
        if self.metadata.get("model_status") != "PROTOTYPE":
            raise ValueError("The packaged model must declare PROTOTYPE status")
        with (self.bundle_directory / "calibrator.pkl").open("rb") as file:
            self.calibrator = pickle.load(file)
        if self.calibrator.method != self.metadata["calibration_method"]:
            raise ValueError("Model and calibrator metadata do not match")
        self.model = CatBoostClassifier()
        self.model.load_model(str(self.bundle_directory / "model.cbm"))
        saved_features = self.model.feature_names_
        if saved_features and saved_features != self.transformer.model_features:
            raise ValueError("CatBoost feature names do not match the saved schema")

    def operating_mode_metadata(self, name: str | None = None) -> dict:
        """Return a copy of the selected operating-policy metadata."""
        mode = name or self.thresholds["default_mode"]
        if mode not in self.operating_modes:
            raise ValueError(f"Unknown operating mode: {mode}")
        return dict(self.operating_modes[mode])

    def predict(self, application: dict, operating_mode: str | None = None) -> dict:
        """Return probability and a threshold-derived pathway classification."""
        features = self.transformer.transform_application(application)
        raw_probability = self.model.predict_proba(features)[:, 1]
        probability = float(self.calibrator.predict(raw_probability)[0])
        mode = operating_mode or self.thresholds["default_mode"]
        policy = self.operating_mode_metadata(mode)
        threshold = float(policy["threshold"])
        return {
            "commission_probability": probability,
            "predicted_pathway": "COMMISSION_RISK" if probability >= threshold else "STAFF",
            "threshold": threshold,
            "operating_mode": mode,
            "operating_mode_definition": policy["definition"],
            "model_version": self.metadata["model_version"],
            "feature_schema_version": self.metadata["feature_schema_version"],
            "model_status": self.metadata["model_status"],
        }
