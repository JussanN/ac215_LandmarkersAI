# Post-prototype improvement plan

This plan starts after the frozen `prototype-2025-v1` course model. Improvements
should be tested as new candidates while the current bundle remains reproducible.

## Priorities

| Priority | Improvement | Expected value | Effort | Why |
|---|---|---|---|---|
| `NEXT` | Improve unknown and ambiguous worktype normalization | High | Medium | Proposed work is the strongest signal, and normalization gaps are common and underpredicted. |
| `NEXT` | Targeted windows and signage false-negative analysis | High | Medium | These high-volume families have weaker recall than structural categories. |
| `NEXT` | Establish the July 2024 rule effective date and measure drift | High | Low–medium | The current prototype cannot distinguish rule drift from ordinary temporal variation. |
| `NEXT` | Add BBL and named historic-district context with memorization tests | High | Medium | Current data cannot measure generalization at these property and district levels. |
| `NEXT` | Reserve a future complete year as an untouched holdout | High | Time-dependent | It is needed to decide whether the full model's stronger 2025 result generalizes. |
| `MEDIUM_TERM` | Add prediction-time regulatory-context features | Medium–high | Medium–high | Master-plan and independently derived rule context may add legitimate signal. |
| `MEDIUM_TERM` | Set threshold policy from user and operational costs | Medium | Medium | Recall and review workload should reflect a defined product audience. |
| `MEDIUM_TERM` | Monitor and, when needed, refresh calibration | Medium | Medium | Calibration can drift even when ranking performance remains stable. |
| `MEDIUM_TERM` | Build an evidence-based explanation layer | Medium | Medium–high | Users need understandable associations together with regulatory evidence. |
| `PRODUCTION` | Monitoring, governance, rollback, security, and approval process | High | High | These controls are required before relying on the model beyond a course prototype. |

## Phase 1: Feature quality improvements

### Worktype normalization

Review the raw phrases behind unknown and ambiguous cases. Improve spelling and
abbreviation handling, synonyms, and combined descriptions while preserving the
original text for review. Maintain a curated canonical taxonomy and deterministic
rules as the baseline.

Preserve distinctions that can change pathway risk:

- `UNDERPINNING` versus `NO UNDERPINNING`
- illuminated versus non-illuminated signage
- primary versus non-primary facade
- interior-only versus exterior alterations

Evaluate rule-based normalization, keyword or phrase extraction, and negation-aware
NLP. A hybrid deterministic plus NLP approach is reasonable when NLP is limited to
uncertain phrases and its output stays reviewable. Embeddings may help group true
semantic variants, but they should not blindly replace rules or collapse negation.

### Windows

Perform false-negative review for window applications. Test prediction-time fields
for replacement versus repair, material, profile, dimensions, street visibility,
primary-facade placement, historic-window status, and storefront versus residential
use. Add a feature only when the source is realistically available for a new
application and the distinction is repeatable.

### Signage

Review illuminated versus non-illuminated, business versus institutional, new sign
versus wording change, dimensions, mounting type, and historic-facade context.
Confirm that current normalization keeps these concepts distinct before adding
model complexity.

### Structural work

Retain the strong structural, underpinning, occupiable-work, and new-construction
signals. Test richer distinctions for calibration and false positives rather than
optimizing recall that is already high.

## Phase 2: Property and historic context

Recover BBL, BIN when reliable and useful, named historic district, individual
landmark identifier, building type, construction year, and district-specific
master-plan applicability. All fields must be available when the prediction is
made.

Geographic identifiers can memorize past outcomes. Every candidate using them must
report performance for seen and unseen BBLs, blocks, and historic districts, with
sample and Commission counts. Compare against a model without the identifier to
separate useful regulatory context from memorization.

## Phase 3: Regulatory-context features

Test context known before review, including master-plan applicability, designation
type, historic-district constraints, and an applicable rule family determined
independently from the outcome.

Continue excluding `review_type`, `regulation_type`, decision date, docket, and
post-review permit or certificate fields. Treat `regulation_number` as high-risk
unless its provenance proves that it exists before pathway determination.

## Phase 4: Temporal robustness and rule drift

Establish the authoritative effective date of the July 2024 LPC update. Then compare
pre- and post-change PR-AUC, Commission recall and precision, Brier score,
calibration, worktype mix, and important feature associations. Decide whether the
update warrants retraining or a model-version boundary.

Ongoing drift monitoring should track target prevalence, PR-AUC, Brier score, ECE,
reliability curves, worktype frequencies, unseen categories, and major feature
distributions.

## Phase 5: Untouched future evaluation

Reserve a future complete labeled year. Freeze features, hyperparameters,
calibration, and thresholds before opening it. Compare the compact prototype, full
prototype candidate, and improved candidate once. This test should resolve whether
the full model's higher 2025 PR-AUC reflects repeatable generalization.

Define pass/fail criteria before evaluation. At minimum require no material PR-AUC
collapse, acceptable Commission recall at the chosen policy, tolerable calibration
error, and no unexplained failure for major borough or worktype groups.

## Phase 6: Threshold policy

Quantify the cost of false Staff reassurance and unnecessary Commission-risk flags.
Possible policies include a homeowner-oriented high-recall mode, a balanced mode
for professionals or expeditors, and a high-precision internal mode. Changing a
threshold does not require retraining the model; thresholds should remain versioned
policy metadata outside the weights.

## Phase 7: Calibration monitoring

As labels arrive, track reliability curves, Brier score, ECE, and calibration
slope and intercept where practical. Recalibrate on an appropriate recent labeled
period when probability quality degrades, even if PR-AUC remains stable. Version a
new calibrator as a new complete model bundle.

## Phase 8: Explanation layer

Combine calibrated probability and major predictive features with applicable
regulations, master-plan evidence, and relevant precedents. Describe model features
as **factors associated with historical Commission review**, never as causal reasons
that the Commission will reach a result.

## Phase 9: Agent integration

Recommended agent-state fields are:

```text
commission_probability
pathway_prediction
operating_mode
operating_mode_definition
model_version
model_status
```

Probability and pathway prediction support reasoning. The operating mode explains
the policy that produced the classification. Model version supports provenance,
and `PROTOTYPE` warns downstream components about validation limits. Do not store
`1 - commission_probability` as generic `model_confidence`; either remove that
field or define separate, properly measured confidence metadata.

## Phase 10: Production readiness beyond the course

Before production use, require an untouched holdout, stronger subgroup validation,
model and data-quality monitoring, drift detection, explicit retraining criteria,
rollback capability, a version registry, reproducible training, documented model
approval, richer error analysis, appropriate privacy and security review, and
tested user-facing uncertainty language.

## Concrete next experiments

### 1. Worktype normalization experiment

Compare current normalization, improved deterministic rules, and a hybrid
deterministic plus NLP approach on the same frozen temporal splits. Measure PR-AUC,
Commission recall, Brier score and ECE, unknown and ambiguous rates, and feature
stability. Review changes in the actual phrases assigned to each canonical code.

### 2. Windows and signage error analysis

Collect false negatives and correctly detected Commission cases for each family.
Compare raw descriptions and available proposal attributes. Propose only features
supported by a repeatable source, then test each family-specific addition against
the current compact model for recall, precision, calibration, and temporal stability.

### 3. Geographic generalization experiment

Add BBL and district identifiers to an experimental dataset. Train on the normal
2019–2023 period, then report seen versus unseen BBL, block, and district performance
for later periods. Compare against the compact prototype and require sufficient
positive counts before drawing conclusions.

### 4. July 2024 drift experiment

Record the authoritative effective date before analysis. Freeze the comparison
definition, evaluate the periods immediately before and after the change, and check
target prevalence, ranking, calibration, feature distributions, and error types.

### 5. Future holdout experiment

Register the candidate bundles and pass/fail criteria before accessing the future
year. Run each frozen bundle once and retain all results, including unfavorable
ones. Do not use the holdout to revise features, calibration, or thresholds.

