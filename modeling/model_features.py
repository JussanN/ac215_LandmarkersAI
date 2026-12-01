"""Shared feature transformation for model training and inference."""

from __future__ import annotations

from dataclasses import dataclass
import re

import pandas as pd


def work_tokens(values: pd.Series) -> list[str]:
    """Get the sorted token vocabulary from training data only."""
    return sorted({token.strip() for value in values.fillna("") for token in str(value).split(";") if token.strip()})


def expand_features(
    frame: pd.DataFrame,
    config: dict,
    tokens: list[str] | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Expand work tokens and retain the prediction-time categorical fields."""
    categorical = config["categorical_features"]
    token_column = config["work_token_column"]
    tokens = work_tokens(frame[token_column]) if tokens is None else tokens
    result = frame[categorical].replace("", "UNKNOWN").fillna("UNKNOWN").copy()
    token_sets = (
        frame[token_column]
        .fillna("")
        .map(lambda value: {token.strip() for token in str(value).split(";") if token.strip()})
    )
    token_frame = pd.DataFrame(
        {token: token_sets.map(lambda values, name=token: int(name in values)) for token in tokens}
    )
    return pd.concat([result, token_frame], axis=1), tokens


@dataclass(frozen=True)
class ModelFeatureTransformer:
    """Expand normalized work tokens and enforce one saved feature schema."""

    categorical_features: list[str]
    work_token_column: str
    work_tokens: list[str]
    model_features: list[str]
    schema_version: str
    categorical_values: dict[str, list[str]]

    @classmethod
    def from_training_data(
        cls,
        frame: pd.DataFrame,
        categorical_features: list[str],
        work_token_column: str,
        model_features: list[str],
        schema_version: str,
    ) -> "ModelFeatureTransformer":
        """Learn the allowed model schema from training rows only."""
        tokens = work_tokens(frame[work_token_column])
        available = set(categorical_features + tokens)
        missing = sorted(set(model_features) - available)
        if missing:
            raise ValueError(f"Model features are unavailable in training data: {missing}")
        return cls(
            categorical_features=categorical_features,
            work_token_column=work_token_column,
            work_tokens=tokens,
            model_features=model_features,
            schema_version=schema_version,
            categorical_values={
                name: sorted(set(frame[name].replace("", "UNKNOWN").fillna("UNKNOWN")) | {"UNKNOWN"})
                for name in categorical_features
            },
        )

    @property
    def required_inputs(self) -> list[str]:
        """List the six fields a new application must supply."""
        return [self.work_token_column, *self.categorical_features]

    def transform_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Expand prepared rows into the saved model feature columns."""
        missing = sorted(set(self.required_inputs) - set(frame.columns))
        if missing:
            raise ValueError(f"Missing required model inputs: {missing}")
        config = {
            "categorical_features": self.categorical_features,
            "work_token_column": self.work_token_column,
        }
        expanded, _ = expand_features(frame, config, self.work_tokens)
        return expanded[self.model_features]

    def transform_application(self, application: dict) -> pd.DataFrame:
        """Validate one prepared application and return a model-ready row."""
        supplied = set(application)
        required = set(self.required_inputs)
        missing = sorted(required - supplied)
        unexpected = sorted(supplied - required)
        if missing:
            raise ValueError(f"Missing required model inputs: {missing}")
        if unexpected:
            raise ValueError(f"Unexpected model inputs: {unexpected}")
        for feature in self.categorical_features:
            if not isinstance(application[feature], str) or not application[feature].strip():
                raise ValueError(f"{feature} must be a nonempty string")
        for feature in self.categorical_features:
            value = application[feature].strip()
            if feature == "feature_borough_block":
                if value != "UNKNOWN" and not re.fullmatch(r"[^:]+:[^:]+", value):
                    raise ValueError("feature_borough_block must use BOROUGH:BLOCK format")
                borough = application.get("feature_borough", "UNKNOWN").strip()
                if value != "UNKNOWN":
                    block_borough = value.split(":", 1)[0]
                    allowed_boroughs = self.categorical_values.get("feature_borough", [])
                    if block_borough not in allowed_boroughs:
                        raise ValueError(f"Unsupported borough in feature_borough_block: {block_borough}")
                    if block_borough != borough:
                        raise ValueError("feature_borough_block must match feature_borough")
            elif value not in self.categorical_values.get(feature, []):
                raise ValueError(f"Unsupported value for {feature}: {value}")
        work_value = application[self.work_token_column]
        if not isinstance(work_value, str):
            raise ValueError(f"{self.work_token_column} must be a semicolon-delimited string")
        supplied_tokens = {token.strip() for token in work_value.split(";") if token.strip()}
        if not supplied_tokens:
            raise ValueError(f"{self.work_token_column} must contain at least one token")
        unknown = sorted(supplied_tokens - set(self.work_tokens))
        if unknown:
            raise ValueError(f"Work tokens are incompatible with schema {self.schema_version}: {unknown}")
        return self.transform_frame(pd.DataFrame([application]))

    def to_dict(self) -> dict:
        """Convert the learned feature schema to JSON-ready values."""
        return {
            "schema_version": self.schema_version,
            "categorical_features": self.categorical_features,
            "work_token_column": self.work_token_column,
            "work_tokens": self.work_tokens,
            "model_features": self.model_features,
            "required_inputs": self.required_inputs,
            "categorical_values": self.categorical_values,
        }

    @classmethod
    def from_dict(cls, values: dict) -> "ModelFeatureTransformer":
        """Rebuild a feature transformer from a saved schema."""
        return cls(
            categorical_features=values["categorical_features"],
            work_token_column=values["work_token_column"],
            work_tokens=values["work_tokens"],
            model_features=values["model_features"],
            schema_version=values["schema_version"],
            categorical_values=values.get("categorical_values", {}),
        )


def project_front_facade(application: dict, schema: ModelFeatureTransformer) -> tuple[dict, bool]:
    """Apply the MS4 projection only to its known, untrained facade token."""
    column = "feature_work_tokens"
    front = "facade_locations_front_facade"
    value = application.get(column)
    if not isinstance(value, str):
        return application, False
    tokens = [token.strip() for token in value.split(";") if token.strip()]
    if front not in tokens:
        return application, False
    if (
        schema.schema_version != "1.0.0"
        or schema.work_token_column != column
        or front in schema.work_tokens
        or front in schema.model_features
    ):
        return application, False
    remaining = [token for token in tokens if token != front]
    if not remaining or set(remaining).difference(schema.work_tokens):
        return application, False
    return {**application, column: "; ".join(remaining)}, True
