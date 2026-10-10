# LPC review-pathway prototype

## Prototype selection

The official course-project prototype is the **34-feature compact CatBoost** with
sigmoid calibration. `BALANCED` is its default operating mode. The bundle status
is `PROTOTYPE` and its version is `prototype-2025-v1`.

The compact model was selected under the declared 2024-only rule. It achieved
higher 2024 PR-AUC than the full model and uses 34 rather than 161 features. The
full model later achieved higher PR-AUC on the 2025 development test; this remains
an important question for a future untouched holdout.

## Primary performance

| Model | 2024 PR-AUC | 2025 development-test PR-AUC | 2024 Brier | 2025 Brier |
|---|---:|---:|---:|---:|
| Compact CatBoost | 0.3665 | 0.3586 | 0.01190 | 0.01563 |
| Full CatBoost | 0.3579 | 0.3785 | 0.01210 | 0.01529 |
| Logistic baseline | 0.3176 | 0.3219 | 0.01254 | 0.01622 |

The 2025 period is a development test that has been inspected during model
development. It is not an untouched final holdout.

## Operating modes

All thresholds and metrics below were selected from 2024 validation data.

| Mode | Threshold | Commission recall | Commission precision | Flag rate | Use |
|---|---:|---:|---:|---:|---|
| `HIGH_RECALL` | 0.0139 | 80.4% | 6.2% | 20.1% | Capture more possible Commission cases at a larger review workload. |
| `BALANCED` | 0.0314 | 65.7% | 12.8% | 8.0% | Balance Commission detection with the share requiring added attention. |
| `HIGH_PRECISION` | 0.2351 | 30.4% | 44.3% | 1.1% | Flag fewer cases and require stronger model evidence. |

`BALANCED` is the prototype default because it provides moderate Commission
recall while flagging about 8% of validation applications. The threshold is far
below `0.5` because Commission review is rare and the policy was selected by
recall and workload rather than accuracy.

## Known strengths

- Proposed-work features provide most of the predictive signal. New construction,
  structural work, underpinning, occupiable work, lighting, and security show
  particularly strong Commission associations.
- Location adds modest predictive signal, and historic designation adds a small,
  repeatable improvement.
- Compact-model PR-AUC changed by only `-0.0079` from 2024 to 2025.
- The deployed output is a calibrated Commission probability with an independently
  configurable operating policy.
- Training and inference share one feature transformer and the complete bundle is
  versioned and reproducible.

## Known limitations

- Commission review is rare, producing moderate recall and low precision at the
  higher-recall operating points.
- Worktype performance varies materially. Window and signage recall is weaker than
  several structural families.
- Unknown and ambiguous work descriptions remain normalization concerns and show
  underprediction in the development-test diagnostics.
- The unseen-block sample has only 77 applications and 5 Commission cases. It does
  not support a strong geographic-generalization conclusion.
- Manhattan and Brooklyn behave reasonably similarly, while the other boroughs
  contain too few Commission cases for stable comparisons.
- Current modeling data contain no BBL or named historic-district field.
- July 2024 regulatory-drift analysis is pending an authoritative effective date.
- No future unseen year has been reserved and evaluated as a final holdout.

## Appropriate use

The model estimates:

```text
P(Commission review | information available at application time)
```

It provides one pathway-risk signal for the downstream LPC agent. The agent should
combine it with property resolution, designation information, applicable master
plans, Title 63 evidence, relevant precedents, and checks for missing evidence.

The returned `model_version` supports reproducibility, auditability, debugging,
monitoring, and comparison of historical predictions. It identifies the complete
prediction bundle. It is not explanatory evidence for an individual prediction.

## Inappropriate use

The model does not determine legal compliance, identify the authoritative rule,
resolve whether a master plan supersedes general rules, replace regulatory
retrieval, or make the agent's final answer. A threshold classification of
`COMMISSION_RISK` is a screening result, not a deterministic LPC ruling.

Use `commission_probability` directly. Do not describe
`1 - commission_probability` as generic model confidence.

