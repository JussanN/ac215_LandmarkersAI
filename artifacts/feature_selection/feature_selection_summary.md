# Feature-selection summary

## Target and data

The target is `review_type`, encoded as Commission = 1 and Staff = 0.

- train: 34,007 rows; 490 Commission (1.44%)
- validation: 6,588 rows; 102 Commission (1.55%)
- test: 7,054 rows; 142 Commission (2.01%)

Five-fold stratified cross-validation is run only inside the 2019–2023 training
set. The existing 2024 validation and 2025 test files remain temporal checks.
The test period was previously inspected during normalization review, so it is
useful for this prototype but is not a pristine final test set.

## Leakage decisions

- `review_type`: Prediction target; never include it among predictors.
- `audit_docket`: Application identifier that can memorize individual cases and is not a reusable predictor.
- `audit_decision_date`: Generated after review and unavailable when the prediction is made.
- `audit_regulation_type`: This field is mapped directly to the review_type target.

`audit_received_date`, raw work text, raw designation text, and lot remain
investigation fields. They are excluded from the primary experiments. No
`regulation_number` field is present in the modeling CSV; if one is added later,
it must be treated as high risk until its assignment timing is confirmed.

## Model comparison

| model | evaluation | pr_auc | roc_auc | f1 | precision | recall | balanced_accuracy | brier_score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dummy_prior | validation | 0.0155 | 0.5 | 0.0 | 0.0 | 0.0 | 0.5 | 0.0152 |
| dummy_prior | test | 0.0201 | 0.5 | 0.0 | 0.0 | 0.0 | 0.5 | 0.0198 |
| logistic_l2 | validation | 0.3176 | 0.8923 | 0.188 | 0.7333 | 0.1078 | 0.5536 | 0.0125 |
| logistic_l2 | test | 0.3219 | 0.8832 | 0.2235 | 0.6786 | 0.1338 | 0.5663 | 0.0162 |
| logistic_l1 | validation | 0.3096 | 0.8989 | 0.2034 | 0.75 | 0.1176 | 0.5585 | 0.0127 |
| logistic_l1 | test | 0.3179 | 0.8836 | 0.2299 | 0.625 | 0.1408 | 0.5696 | 0.0163 |
| catboost | validation | 0.3569 | 0.915 | 0.193 | 0.9167 | 0.1078 | 0.5538 | 0.0123 |
| catboost | test | 0.3627 | 0.9023 | 0.129 | 0.7692 | 0.0704 | 0.535 | 0.016 |

All classification metrics use a 0.5 threshold. PR-AUC is the primary ranking
metric because Commission reviews are rare. Brier score is included to assess
probability quality. CatBoost uses native categorical fields; logistic models
fit one-hot encoding inside each fold.

## Grouped ablation

| configuration | feature_count | pr_auc | roc_auc | f1 | precision | recall | balanced_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| location_only | 2 | 0.0189 | 0.5673 | 0.0 | 0.0 | 0.0 | 0.5 |
| proposed_work_only | 156 | 0.3321 | 0.9113 | 0.1739 | 0.7692 | 0.098 | 0.5488 |
| location_plus_work | 158 | 0.3527 | 0.9157 | 0.1579 | 0.75 | 0.0882 | 0.5439 |
| location_work_designation | 75 | 0.3511 | 0.9153 | 0.1754 | 0.8333 | 0.098 | 0.5489 |
| full_leakage_safe | 161 | 0.3569 | 0.915 | 0.193 | 0.9167 | 0.1078 | 0.5538 |

## Leading and stable predictors

The ten largest mean absolute SHAP associations are:

- `work_interior`
- `facade_locations_interior`
- `work_unknown`
- `facade_locations_primary_facade`
- `actions_alter`
- `historic_status_known`
- `modifier_scope_ambiguous`
- `unknown_worktype_present`
- `feature_borough`
- `work_addition_new_construction`

The rule-based final recommendation keeps a feature when at least two of four
signals place it in the leading group: mutual information, permutation rank,
SHAP rank, and L1 selection in at least 60% of folds. A kept feature must also
avoid the `unstable` label and must not reduce validation PR-AUC when permuted.
It must have permutation importance larger than its repeat variation or L1
selection in at least 80% of folds. Stability is based on CatBoost rank variation:
standard deviation no more than 10% of all feature ranks is `stable`, 10–25% is
`moderately stable`, and greater than 25% is `unstable`.

Recommended features for this prototype:

- `work_interior`
- `facade_locations_primary_facade`
- `historic_status_known`
- `feature_borough`
- `work_addition_new_construction`
- `work_signage`
- `work_security`
- `occupiable_status_known`
- `actions_new`
- `work_lighting`
- `feature_is_individual_landmark`
- `feature_is_historic_district`
- `actions_replace`
- `facade_locations_known`
- `occupiable_status_occupiable`
- `existing_status_known`
- `historic_status_original`
- `facade_locations_rooftop`
- `underpinning_status_known`
- `existing_status_new`
- `work_storefront`
- `facade_locations_rear_yard`
- `underpinning_status_present`
- `visibility_non_visible`
- `work_excavation_structural`
- `actions_recreate`
- `visibility_conflict`
- `feature_borough_block`
- `historic_status_historic`
- `existing_status_conflict`
- `work_fire_escape`
- `historic_status_conflict`
- `occupiable_status_conflict`
- `work_windows_doors__historic_status_historic`

## Semantic contrasts

| feature | present_count | commission_rate_when_present | commission_rate_when_absent | mean_absolute_shap | mean_shap_when_present |
| --- | --- | --- | --- | --- | --- |
| underpinning_status_present | 17 | 0.5294 | 0.0142 | 0.0079 | 1.3445 |
| underpinning_status_absent | 46 | 0.2391 | 0.0139 | 0.0014 | 0.1267 |
| illumination_status_illuminated | 29 | 0.0345 | 0.0154 | 0.0002 | 0.04 |
| illumination_status_non_illuminated | 0 |  | 0.0155 | 0.0 |  |

Underpinning presence/absence and illuminated/non-illuminated distinctions stay
as separate indicators. Their association can differ, so they must not be
collapsed into a single semantic category.

## Limitations and next checks

- Commission examples remain scarce, so precision and recall can move noticeably
  between time periods.
- The 0.5 classification threshold has high precision and low recall. Threshold
  selection should be a separate decision based on how the application will use
  the predicted likelihood.
- Borough/block can capture real geographic context and property memorization;
  review its temporal stability and unseen-block performance before production.
- Master-plan applicability and detailed building attributes are unavailable in
  the current prediction-time feature contract.
- Raw applicant work text was retained for audit but not modeled. A later
  diagnostic can compare a simple text baseline with the normalized tokens
  without changing the production feature contract.
- The first production experiment should retain the explicit normalized work
  tokens and designation flags, then revisit INVESTIGATE features one family at
  a time.

Feature importance and SHAP values indicate predictive association, not causal effects.
