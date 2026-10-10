# Review-pathway modeling

This folder trains a prototype that estimates the probability that an LPC permit
application follows the Commission review pathway. A Staff/Commission-risk label
is derived from that probability with a separately stored operating threshold.

## Selected prototype

The official course prototype is `prototype-2025-v1`: the 34-feature compact
CatBoost model with sigmoid calibration and `BALANCED` as its default operating
mode. Its status is `PROTOTYPE`.

It was selected using the declared 2024-only rule: compact CatBoost had 2024
PR-AUC `0.3665`, compared with `0.3579` for full CatBoost, while using 34 rather
than 161 features. Full CatBoost later performed better on the 2025 development
test (`0.3785` versus `0.3586`), so the choice must be checked on a future
untouched holdout rather than changed using 2025.

## Setup and commands

Run commands from the repository root:

```bash
uv sync --project modeling --locked

# Reproduce feature selection when needed
uv run --project modeling --locked python -m modeling.feature_selection

# Train, evaluate, calibrate, select thresholds, and package the model
uv run --project modeling --locked python -m modeling.train_pathway_model all

# Run the focused tests
uv run --project modeling --locked python -m pytest -q modeling/tests
```

Feature selection saves only the recommended feature table and its readable
summary in `artifacts/feature_selection`.

The `all` command compares a logistic baseline, a full CatBoost model, and a
compact CatBoost model. CatBoost tuning is deliberately limited to a small grid.
The models use the natural class distribution; class weights are disabled in the
initial experiment.

## Time periods and leakage controls

The workflow uses the existing CSVs in `data/datasets/modeling`:

- 2019–2023: model training
- 2024: hyperparameter selection, early stopping, calibration selection, and
  threshold selection
- 2025: development test after the 2024 choices are frozen
- a future complete year: untouched final evaluation

The 2025 period has already been inspected during development, so it is not a
pristine holdout. Target, regulation type, decision date, docket, and any future
regulation number are excluded from model features. Work-token vocabulary and
categorical preprocessing are learned from the training period only.

## Calibration and thresholds

Raw, sigmoid, and isotonic calibration are compared with out-of-fold predictions
within 2024. The chosen calibrator is then fit on all 2024 predictions and applied
unchanged to 2025. Selection considers Brier score, expected calibration error,
and preservation of PR-AUC.

The workflow does not assume that `0.5` is useful for this rare outcome. It derives
`HIGH_RECALL`, `BALANCED`, and `HIGH_PRECISION` thresholds from configured 2024
Commission-recall targets. Thresholds live in `thresholds.json`, separate from
the CatBoost weights, so the application can choose an operating mode without
retraining.

`BALANCED` uses threshold `0.0314013487`, selected on 2024 validation data. It
achieved Commission recall `65.7%`, Commission precision `12.8%`, and flagged
`8.0%` of applications. It is the default because it balances Commission
detection with prototype review workload. `HIGH_RECALL` and `HIGH_PRECISION`
remain available when a different policy cost is appropriate.

Evaluation tables are written to `artifacts/model_evaluation`. The versioned
inference bundle is in `artifacts/models/lpc_pathway/prototype-2025-v1`.

## Inference

The model is already queryable locally. It accepts the six normalized fields in
`proposal["model_inputs"]`, produced by `data.preparation.prepare_proposal`:

```text
feature_work_tokens
feature_borough
feature_borough_block
feature_is_individual_landmark
feature_is_historic_district
feature_is_scenic_landmark
```

Do not build these fields separately in the agent. Reuse `prepare_proposal` so
address resolution, LPC-building lookup, and worktype normalization stay aligned
with model training.

For local Python use:

```python
from pathlib import Path

from modeling.predictor import PathwayPredictor

predictor = PathwayPredictor(
    Path("artifacts/models/lpc_pathway/prototype-2025-v1")
)
result = predictor.predict(proposal["model_inputs"], operating_mode="BALANCED")
print(result["commission_probability"])
print(result["predicted_pathway"])
print(result["operating_mode_definition"])
print(result["model_version"])
print(result["model_status"])
```

`commission_probability` is the primary output. `predicted_pathway` is the
policy-specific `STAFF` or `COMMISSION_RISK` classification derived from that
probability and the selected operating-mode threshold.

For a saved JSON object containing those six model inputs:

```bash
uv run --project modeling --locked python -m modeling.train_pathway_model predict \
  --bundle artifacts/models/lpc_pathway/prototype-2025-v1 \
  --input-json /path/to/model_inputs.json \
  --operating-mode BALANCED
```

The predictor rejects missing fields, extra fields, malformed work tokens,
unsupported low-cardinality categories, and schema mismatches. A valid unseen
block remains supported by CatBoost.

## Remaining work for agent queries

The model is not yet connected to an agent service or HTTP endpoint. To use it in
the application, the team should:

1. Add a small agent-side wrapper that calls `prepare_proposal(address, proposed_work)`
   and then `predictor.predict(proposal["model_inputs"])`.
2. Load `PathwayPredictor` once when the agent starts, using a configured,
   read-only path to `artifacts/models/lpc_pathway/prototype-2025-v1`.
3. Include the model runtime dependencies (`catboost`, `pandas`, and
   `scikit-learn`) and the packaged bundle in the agent deployment.
4. Handle unavailable GeoSearch, building-lookup, or model-bundle inputs clearly;
   do not silently replace a failed prediction with a default result.
5. Add one integration test proving that agent proposal preparation produces the
   same inputs accepted by the packaged predictor.

No retraining is required to query the current prototype. A separate prediction
service is only needed later if multiple services need the model or if independent
model deployment and scaling become necessary.

The bundle version uses the simple convention `prototype-<last-data-year>-v<n>`.
Increment `v<n>` when a new prototype bundle changes while using the same final
data year.

`model_version` identifies the complete prediction bundle: model weights, feature
set, worktype transformation, calibrator, threshold definitions, and schema. It
supports reproducibility, auditability, debugging, monitoring, historical
comparison, and detection of behavior changes. The agent does not use the version
as evidence for why one application received a prediction.

## Model responsibility

The model estimates:

```text
P(Commission review | information available at application time)
```

It provides one evidence source for the LPC agent. The agent should combine it
with property resolution, designation data, master-plan logic, Title 63 evidence,
precedents, and missing-evidence checks.

The model does not determine legal compliance, give authoritative rule
interpretations, identify the exact applicable regulation, decide whether a master
plan supersedes general rules, replace regulatory retrieval, or make the final
answer by itself. `COMMISSION_RISK` is a threshold-based screening classification.

Use `commission_probability` as the probability output. Do not treat
`1 - commission_probability` as generic model confidence. Future agent integration
should remove a generic `model_confidence` field or define it using separately
validated confidence metadata.

## Limits

Commission cases are rare, so subgroup results with few Commission examples are
marked for caution. Location features can memorize past geography and must keep
being checked on unseen blocks. Worktype normalization still produces unknown
and ambiguous cases, and those indicators remain excluded from the compact model.
The exact July 2024 rule effective date is not documented in this repository, so
the pre/post comparison remains unavailable until `regulatory_change_date` is set
in `pathway_model_config.json`. The modeling CSV also lacks BBL and historic
district names, so those two detailed robustness analyses are reported as
unavailable rather than inferred from other fields.

Model probabilities and feature importance describe predictive associations,
not causal explanations.

The concise operational record is in
[`prototype_model_summary.md`](../artifacts/model_evaluation/prototype_model_summary.md).
Prioritized work after the course prototype is in
[`post_prototype_improvement_plan.md`](../artifacts/model_evaluation/post_prototype_improvement_plan.md).
