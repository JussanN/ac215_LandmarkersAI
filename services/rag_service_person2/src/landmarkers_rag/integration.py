"""Optional bridge to Person 1's existing proposal preparation and CatBoost model.

The RAG API also accepts an already-produced prediction and needs none of the
model runtime dependencies. This helper never substitutes a default prediction.
"""
from __future__ import annotations

from contextlib import contextmanager
import importlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Iterator

from .schemas import Prediction, QueryRequest


class IntegrationError(RuntimeError):
    """An unavailable or incompatible Person 1 component prevented inference."""


def prediction_from_person1(result: dict, shap_factors: list | None = None) -> Prediction:
    """Validate the producer's exact fields, with optional application-local SHAP.

    Missing threshold/version/policy metadata and contradictory labels raise
    validation errors. Nothing is guessed from the numerical probability.
    """
    payload = dict(result)
    if shap_factors is not None:
        if "shap_factors" in payload:
            raise ValueError("Supply SHAP either in result or shap_factors, not both")
        payload["shap_factors"] = shap_factors
    return Prediction.model_validate(payload)


@contextmanager
def _repository_imports(repo_root: Path) -> Iterator[None]:
    """Add the requested checkout while refusing cached modules from elsewhere."""
    namespaces = ("data", "modeling", "services.property_resolver")
    for name, module in tuple(sys.modules.items()):
        if any(name == prefix or name.startswith(prefix + ".") for prefix in namespaces):
            locations = list(getattr(module, "__path__", []))
            if getattr(module, "__file__", None):
                locations.append(module.__file__)
            if any(not Path(location).resolve().is_relative_to(repo_root) for location in locations):
                raise IntegrationError(
                    f"Module {name!r} is already loaded from another location. "
                    "Run the predict command in a fresh process for this repository."
                )
    sys.path.insert(0, str(repo_root))
    try:
        importlib.invalidate_caches()
        yield
    finally:
        # Remove only this insertion; do not remove paths supplied by the caller.
        sys.path.remove(str(repo_root))


def _json_native(value: Any) -> Any:
    """Convert common scalar/container outputs without stringifying unknown data."""
    if hasattr(value, "model_dump"):
        return _json_native(value.model_dump(mode="json"))
    if hasattr(value, "item") and callable(value.item):
        return _json_native(value.item())
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise IntegrationError("Prepared proposal JSON must use string dictionary keys")
        return {key: _json_native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_native(item) for item in value]
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise IntegrationError(
        f"Person 1 returned non-JSON data ({type(value).__name__}); "
        "adapt that producer explicitly before sending it to RAG."
    )


def _local_shap(predictor: Any, model_inputs: dict) -> tuple[list[dict], dict]:
    """Explain this input on the uncalibrated CatBoost raw-margin scale."""
    from catboost import Pool

    features = predictor.transformer.transform_application(model_inputs)
    names = list(features.columns)
    if len(names) > 100:
        raise IntegrationError("Model has more than 100 features; SHAP output would exceed the API limit")
    # Compact models can omit categorical fields present in the training schema.
    categorical = [name for name in predictor.transformer.categorical_features if name in names]
    values = predictor.model.get_feature_importance(
        Pool(features, cat_features=categorical), type="ShapValues"
    )
    if len(values) != 1 or len(values[0]) != len(names) + 1:
        raise IntegrationError("Expected binary CatBoost SHAP shape (1, feature_count + 1)")
    row = values[0]
    baseline = float(row[-1])
    factors = [
        {
            "feature": name,
            "value": _json_native(features.iloc[0, index]),
            "contribution": float(row[index]),
            "scale": "raw_margin",
            "source": "catboost_local_shap_all_features",
        }
        for index, name in enumerate(names)
    ]
    if not math.isfinite(baseline) or any(not math.isfinite(item["contribution"]) for item in factors):
        raise IntegrationError("CatBoost returned non-finite SHAP values")
    factors.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return factors, {
        "source": "catboost_local_shap",
        "scale": "raw_margin",
        "baseline_raw_margin": baseline,
        "reconstructed_raw_margin": baseline + sum(item["contribution"] for item in factors),
        "included_feature_count": len(factors),
        "total_feature_count": len(names),
        "truncated": False,
        "interpretation": (
            "Signed predictive associations for this proposal before probability calibration; "
            "not causal effects, legal reasons, or changes in calibrated probability."
        ),
    }


def create_prediction(
    repo_root: Path,
    bundle: Path,
    address: str,
    proposed_work: str,
    operating_mode: str | None = None,
    include_shap: bool = False,
) -> dict:
    """Create a validated /query request using Person 1's local Python producers.

    Run from the team repository root: its preparation helper may use relative
    data paths. Relative bundle paths are interpreted against ``repo_root``.
    The returned object can be passed as JSON to the Person 2 query endpoint.
    """
    repo_root = Path(repo_root).expanduser().resolve()
    bundle = Path(bundle).expanduser()
    bundle = (repo_root / bundle).resolve() if not bundle.is_absolute() else bundle.resolve()
    required_code = [
        repo_root / "data/preparation/prepare_proposal.py",
        repo_root / "modeling/predictor.py",
    ]
    missing = [str(path) for path in required_code if not path.is_file()]
    if missing:
        raise IntegrationError(
            "Person 1 source is missing: " + ", ".join(missing) + ". "
            "Use the full JussanN/ac215_LandmarkersAI checkout; the context ZIP excludes data/ source."
        )
    required_bundle = [
        "model.cbm", "calibrator.pkl", "model_metadata.json", "feature_schema.json",
        "thresholds.json", "prototype_config.json",
    ]
    missing_bundle = [name for name in required_bundle if not (bundle / name).is_file()]
    if missing_bundle:
        raise IntegrationError(
            f"Incomplete Person 1 bundle at {bundle}: {', '.join(missing_bundle)}. "
            "Obtain the existing versioned prototype bundle and prepared building CSV from Person 1 "
            "using the team's documented data/artifact retrieval process; do not retrain as a fallback."
        )
    try:
        with _repository_imports(repo_root):
            prepare_module = importlib.import_module("data.preparation.prepare_proposal")
            predictor_module = importlib.import_module("modeling.predictor")
            proposal = prepare_module.prepare_proposal(address, proposed_work)
            if not isinstance(proposal, dict) or not isinstance(proposal.get("model_inputs"), dict):
                raise IntegrationError("prepare_proposal must return a dict containing model_inputs")
            predictor = predictor_module.PathwayPredictor(bundle)
            result = predictor.predict(proposal["model_inputs"], operating_mode=operating_mode)
            factors, shap_metadata = _local_shap(predictor, proposal["model_inputs"]) if include_shap else (None, None)
            prediction = prediction_from_person1(_json_native(result), factors)
            context = {
                "input_address": address,
                "proposed_work": proposed_work,
                "source": "Person1.prepare_proposal",
                "prepared_proposal": _json_native({key: value for key, value in proposal.items() if key != "model_inputs"}),
            }
            if shap_metadata is not None:
                context["model_explanation_metadata"] = shap_metadata
            request = QueryRequest(
                query=f"Proposed work at {address}: {proposed_work}",
                property_context=context,
                prediction=prediction,
            )
            # Round-trip asserts the returned payload can be written as strict JSON.
            return json.loads(request.model_dump_json())
    except IntegrationError:
        raise
    except (ImportError, ModuleNotFoundError) as error:
        raise IntegrationError(
            "Cannot import the Person 1 runtime. Install its preparation dependencies and "
            "catboost, pandas, and scikit-learn in this command's environment, and verify "
            "--repo-root points at the full team checkout. "
            f"Original error: {error}"
        ) from error
    except Exception as error:
        raise IntegrationError(
            "Person 1 inference failed; no prediction was substituted. Run from the team repository "
            "root and check GeoSearch availability, the prepared building CSV, model bundle, and "
            f"worktype schema. Original error: {error}"
        ) from error
