# Review-pathway modeling

This folder contains the LandmarkersAI training implementation for estimating
the likelihood that an LPC permit application will require Commission review.
The model converts that probability into either a Staff or Commission-risk
label using a separately saved decision threshold. The packaged Vertex trainer
uploads its model bundle to `gs://landmarkersai/models/model/`.

## Problem, target, and data contract

The prototype estimates `P(Commission review | application information)` for LPC permit applications. `review_type` is encoded as Commission = 1 and Staff = 0, from the approved `regulation_type` mapping. It is a screening model: its thresholded output is `COMMISSION_RISK` or `STAFF`, not a legal or final review decision.

| Period | Role | Rows | Commission | Staff |
| --- | --- | ---: | ---: | ---: |
| 2019–2023 | training | 34,007 | 490 (1.44%) | 33,517 |
| 2024 | validation | 6,588 | 102 (1.55%) | 6,486 |
| 2025 | development test | 7,054 | 142 (2.01%) | 6,912 |

`data.preparation.modeling_policy` assigns non-overlapping periods by received date and rejects repeated dockets across them. It also rejects decisions at or after the next-period cutoff, preventing labels unavailable at the simulated prediction time. The trainer validates date ranges and cross-split docket uniqueness. `review_type`, docket, decision date, regulation type, and a future regulation number are excluded from model features because they leak the outcome or identify cases. Vocabulary and category values are learned from training data only. The 2025 set was inspected during development, so it is a temporal development test, not a formal final holdout. In other words, we saw the 2025 data and analyzed it throughout development, so there could be bias introduced by the decisions made during the model training stage.

## Pipeline and reproduction

`modeling.train_pathway_model` reads the three manifest-declared splits,
expands `feature_work_tokens` to binary indicators, fits candidates, selects
calibration and thresholds on 2024, evaluates 2025, and packages the selected
bundle. `modeling.feature_selection` produces the recommendations used to
define the compact feature set.

```bash
uv sync --project modeling --locked
uv run --project modeling --locked python -m modeling.feature_selection
uv run --project modeling --locked python -m modeling.prepare_datasets \
  --output-dir artifacts/datasets/<dataset-id>
uv run --project modeling --locked python -m modeling.train_pathway_model all \
  --dataset-manifest artifacts/datasets/<dataset-id>/dataset_manifest.json
uv run --project modeling --locked python -m pytest -q modeling/tests
```

Training requires `--dataset-manifest`. It verifies each split's SHA-256, header,
and row count before reading data and takes its temporal periods from the manifest.
`--allow-legacy-input` exists only as a temporary migration escape hatch for the
fixed `data/datasets/modeling` paths.

Inputs comprise five categorical fields (`feature_borough`, `feature_borough_block`, and three designation flags) plus training-derived work-token indicators. The full schema has 161 features; the selected compact schema has 34. Feature selection reports the proposed-work group as the dominant signal: work-only validation PR-AUC was 0.3321, versus 0.0189 for location-only and 0.3569 for the full leakage-safe configuration. Its leading SHAP associations include `work_interior`, work modifiers, and `unknown_worktype_present`; these are predictive associations, not causal explanations.

## Models and selected CatBoost configuration

The first baseline was an L2-regularized logistic regression with one-hot categorical preprocessing. It is a simple, interpretable benchmark for linear comparison. CatBoost was considered because it natively accepts string categorical variables and can model nonlinearities and interactions between work tokens, geography, and designation without one-hot encoding those categorical fields with high cardinality. It also has built in categorical encoding methods that avoid target leakage.

### Why CatBoost was selected

CatBoost was selected over the tested logistic regression baseline because it achieved better 2024 PR-AUC and can learn more complex relationships between work type, location, and designation. This project contains several categorical inputs: borough, block, and landmark designation flags, so CatBoost's native handling of categorical values reduces the need for manual one-hot encoding. This is particularly helpful for a data set with high cardinatliy features.

The training search in `modeling/pathway_model_config.json` evaluates four small CatBoost settings and selects by 2024 PR-AUC. The shipped compact bundle uses:

| Setting | Value | Meaning / status |
| --- | --- | --- |
| iterations | 300 | Explicit; maximum boosting rounds for the selected candidate. |
| depth | 5 | Explicit; shallow tree depth limits interaction complexity. |
| learning rate | 0.05 | Explicit; small additive update per round. |
| `l2_leaf_reg` | 5 | Explicit L2 leaf regularization. |
| loss | `Logloss` | Explicit in `catboost_model`; binary objective. |
| random seed | 42 | Explicit for repeatable configured randomness. |
| class weights | `null` | Explicitly disabled: training uses the natural rare-class distribution. |
| early stopping | 40 rounds | Explicit; validation data drives stopping/model selection. |
| categorical encoding | native CatBoost string categories | Explicit via `cat_features`; CatBoost handles its own categorical statistics. |
| boosting type | CatBoost default (not configured) | The saved config/bundle do not state `Plain` or `Ordered`; do not infer it. |
| grow policy | CatBoost default (not configured) | No non-symmetric grow policy is set; the repository does not explicitly assert symmetric trees. |

The model also tested three other settings:
- 250 rounds, depth 6, learning rate 0.05, L2 regularization 3
- 400 rounds, depth 6, learning rate 0.03, L2 regularization 5
- 250 rounds, depth 7, learning rate 0.05, L2 regularization 10

The training code disables CatBoost output files and detailed training logs.
The packaged trainer records the dataset manifest identity, configuration,
trainer version, Vertex job ID, model output URI, evaluation output URI, and
run ID in `run_metadata.json`.

## Early experiments and results

PR-AUC is primary because Commission cases are rare. Accuracy would be dominated by Staff cases. Results below use each candidate's selected calibration and its 2024 derived balanced threshold.

| Candidate | Features | Calibration | 2024 PR-AUC | 2025 PR-AUC | 2024 precision / recall | 2025 precision / recall |
| --- | ---: | --- | ---: | ---: | --- | --- |
| Logistic L2 baseline | 161 | raw | 0.3176 | 0.3219 | 9.0% / 65.7% | 11.8% / 67.6% |
| CatBoost full | 161 | sigmoid | 0.3579 | 0.3785 | 13.9% / 65.7% | 16.7% / 62.0% |
| CatBoost compact | 34 | sigmoid | 0.3665 | 0.3586 | 12.8% / 65.7% | 16.4% / 62.0% |

Compact CatBoost was selected because it had a slightly higher 2024 PR-AUC than full CatBoost while using many fewer features. Full CatBoost scored better on the reviewed 2025 data, but the team did not switch models based on that development test alone.

The compact model’s performance dropped slightly in 2025: 
- PR-AUC fell by 0.0079 
- Brier score increased from 0.0119 to 0.0156. 

For this reason, it remains a `PROTOTYPE` and will be tested on new 2026 data if CatBoost remains the baseline model.

## Calibration, inference, and explanations

The model tests three ways to adjust predicted probabilities: raw, sigmoid, and isotonic calibration. It uses five-fold testing within the 2024 validation data. It keeps methods with PR-AUC close to the raw model, then chooses the method with better probability accuracy. Sigmoid calibration was selected.

The sigmoid calibrator is trained on all 2024 predictions and then used unchanged for 2025 predictions. The saved model bundle includes the CatBoost model, calibration file, feature schema, thresholds, metadata, and work-type rule hashes.

`BALANCED` is the default prediction mode. Its threshold is `0.0314013487` and it was chosen to find about 65% of 2024 Commission cases.

- In 2024, it flagged 8.0% of applications, with 12.8% precision and 65.7% recall.
- In 2025, it flagged 7.6% of applications, with 16.4% precision and 62.0% recall.

The bundle also includes the following modes:
- `HIGH_RECALL` — flags more potential Commission cases; more false positives.
- `BALANCED` — default; balances detection with review volume.
- `HIGH_PRECISION` — flags fewer cases; requires stronger evidence before predicting Commission.

These modes use different thresholds, so the team can change the review policy without retraining the model.

`PathwayPredictor.predict()` returns the adjusted Commission probability, selected mode and threshold, pathway label, and model versions. SHAP summaries show which features were important to the model’s prediction, but they do not show cause or provide a legal explanation.

## Limits and future directions

Commission cases are rare, so results for small groups may not be reliable. Location features may partly reflect patterns from places the model has already seen. The rule-based work description system also cannot fully handle unknown wording, multiple work types, negation, or detailed qualifiers.

Unknown work text is common: `unknown_worktype_present` appears in 18.0% of both 2024 and 2025 records, and in 17.0%–18.7% of yearly records from 2019–2025. This shows that the current rules do not cover all work descriptions. It does not show that free form descriptions are increasing.

Two future directions are in scope:

1. Test a fine-tuned LLM classifier against CatBoost using the same evaluation data. An LLM may better understand plain language descriptions, multiple work types, negation, and qualifiers. However, it may need more labeled data, cost more to run, and be harder to explain and maintain. It should only replace CatBoost if testing shows a clear benefit. Work types are submitted in sentence-like descriptions, so it could be a good fit.
2. Continue evaluating the prototype on new data and improve the work-type
   rules or model only when evaluation supports the change. Cloud training,
   W&B tracking, and optional Vertex deployment are implemented through
   `ml-workflow` and `model-deploy`.

## Build and publish the Vertex trainer

The trainer archive is self-contained: it includes `trainer.task`, the
LandmarkersAI modeling code, required normalization rules, configuration, and
the approved feature recommendations. Build it with an immutable GCS URI:

```bash
export TRAINER_PACKAGE_URI=\
"gs://landmarkersai/models/trainer/trainer.tar.gz"
sh modeling/package-trainer.sh
```

The command creates `trainer.tar.gz`, uploads it with `gsutil`, and prints its
SHA-256 checksum. Use a new Git-SHA-based URI when you need an immutable
published trainer version. It does not require a repository checkout when Vertex later runs
`python -m trainer.task`.

## Run the W&B Training Experiment

1. From the repository root, prepare a manifest-backed dataset from the selected
prepared-data checkout:

```bash
uv run --project modeling --locked python -m modeling.prepare_datasets \
  --output-dir artifacts/datasets/<dataset-id>
```

2. Configure W&B authentication:

```bash
export WANDB_MODE=online
export WANDB_API_KEY="your_personal_api_key_here"
```

Use ```WANDB_MODE=offline``` to save W&B logs locally without uploading them. Use ```WANDB_MODE=disabled``` to run without W&B tracking.

Do not commit your API key to GitHub. A local `.env` file may provide these
variables for local training. Vertex training retrieves the key from the
`wandb-api-key` Secret Manager secret instead.

3. Run the training experiment:

```bash
uv run --project modeling --locked \
  python -m modeling.train_pathway_model all \
  --dataset-manifest artifacts/datasets/<dataset-id>/dataset_manifest.json
```

4. W&B Tracking

W&B tracking was added around the existing `run_all()` pipeline in `modeling/train_pathway_model.py` without changing the model-training logic.

The pipeline now:
1. Creates one W&B experiment with `wandb.init()`.
2. Records the model name, model version, random seed, calibration methods, and operating mode.
3. Trains three candidate models:
  - `logistic_baseline`  
  - `catboost_full`
  - `catboost_compact`
4. Logs the comparison table for all three models.
5. Logs the calibration results.
6. Records which candidate was selected for production.
7. Uploads the final packaged model bundle as a W&B artifact.
8. Closes the W&B run with `run.finish()`.

This implementation creates one W&B run containing the comparison of all three models. It does not yet create a separate W&B run for each model or log every CatBoost hyperparameter-search trial.
