# Retrain and release the review-pathway classifier

MS5 serves the team's calibrated CatBoost classifier through a private Kubernetes Service. The Desk calls the orchestrator, which passes model inputs and the selected operating mode to the classifier. The response includes the release ID. The Research Desk and RAG can still use Vertex AI for Gemini. The live classifier has its own internal URL, so rotating or deleting a Vertex prediction endpoint does not break this deployment.

## Normal release on GitHub

1. Finish the GKE and GitHub setup described in [the cluster guide](MS5_GKE.md). Configure the repository variables used by the release workflow, including `PREPARED_DATA_URI` (for example `gs://landmarkersai/datasets/prepared`) and `MODEL_RELEASE_ROOT` (for example `gs://landmarkersai/ms5/releases`).
2. Merge a reviewed PR into `main`. The workflow runs container tests, backend coverage and public-route integration tests. It records the current generations of the prepared permits and buildings objects. It downloads the exact permits generation, runs model-data preprocessing, trains, and evaluates the packaged model. A schedule detects GCS source changes without a code change. A `repository_dispatch` event of type `ms5-data-ready` can trigger an earlier check after the data publisher finishes both writes.
3. Open the Actions run. Save its model gate artifact. For a passing candidate it contains measured values, sample counts, the source object generations, release ID, Git commit and model-file checksums. Check the subsequent public smoke-test evidence. A passing gate means the candidate is eligible for deployment. The public smoke test establishes whether the application actually serves it.

The release job uses the MS4 modeling Dockerfile and lock file. The source permits CSV is external to the ZIP (its DVC pointer is included). The prepared buildings generation identifies the companion lookup data release. Buildings do not enter the classifier training matrix. The shared training code reads permits, removes ineligible cases and repeated dockets, normalizes work descriptions, and produces three chronological CSVs and their checksums. It uses the repository's versioned compact-feature recommendations. MS4 compares logistic regression and full/compact CatBoost candidates, then selects between the CatBoost candidates on validation results. MS5 retests the serialized winner with its saved feature schema, calibrator and balanced threshold.

## Release policy

The default model trains on 2019–2023 cases, tunes and calibrates on 2024, and tests on 2025. All dates come from `modeling/dataset_preparation_config.json`. Rows received in 2026 currently fall outside those windows. For a move to later cohorts, review label maturity and change the split configuration in a PR. The team used 2025 for development in MS4, so it cannot support a claim about unseen 2026 outcomes.

| Measure on the chronological test split | MS4 compact model, archived | Proposed MS5 release rule |
|---|---:|---:|
| Average precision (Commission is the positive class) | 0.359 | At least 0.30 |
| Commission recall at the BALANCED threshold | 0.620 | At least 0.55 |
| Brier score | 0.0156 | At most 0.025 |
| Number of labeled cases | See fresh release report | At least 20 Commission and 100 Staff |

The reference values come from `artifacts/models/lpc_pathway/prototype-2025-v1/evaluation_summary.json`. Average precision tests ranking for the rarer class. Recall measures how many Commission reviews the screening policy captures. Brier score measures probability error. These thresholds give a candidate some room to vary around MS4's results and reject large regressions. They are project choices; the course does not set model cutoffs. A missing result, invalid number, missing class, small test cohort, or failed metric blocks publication. Each production claim should cite the new release's measured results.

The release snapshots the GCS generations of the prepared permits and buildings. The classifier trains on the permits. The deployed orchestrator looks up properties using the exact building generation named in the same release. Keep that generation readable throughout the deployment. For a coordinated refresh, finish publishing both prepared files before dispatching the data-ready event.

## Run the policy checks locally

From the repository root, Python 3.12 can run these policy and publication tests without cloud credentials.

```bash
python3 -m unittest scripts.ms5_ml.test_gate scripts.ms5_ml.test_storage
```

## Reproduce training and publication from WSL or Linux

This command sequence reads the team's prepared GCS objects and writes a **new** model prefix. It is optional when the GitHub release job is used. It requires Bash, Python 3.12, Docker, Git, the authenticated gcloud CLI, read access to inputs, and create access to the release path. Run it from the checked-out Git repository with a clean source tree so the commit in the report identifies the actual code. Model publication does not change the live GKE Deployment.

```bash
export PREPARED_DATA_URI=gs://landmarkersai/datasets/prepared
export MODEL_RELEASE_ROOT=gs://landmarkersai/ms5/releases
export RELEASE_ID="$(git rev-parse --short=12 HEAD)-local-$(date -u +%Y%m%dT%H%M%SZ)"
bash scripts/ms5_ml/source-version.sh
cat var/ms5/model-source.json
bash scripts/ms5_ml/train-release.sh
cat var/ms5/model-gate.json
cat var/ms5/model-uri.txt
```

The source-version command refreshes the snapshot. Training consumes that saved snapshot. If the object changes and its old generation is no longer available, the download stops; capture a fresh snapshot and retry with a new release ID. The script prints a `var/ms5/candidate.*` directory with the local split manifest, candidate files and full MS4 evaluation CSVs. A failing measured candidate leaves its gate report locally. An earlier training error can occur before a report exists.

Use separate cloud identities for the release and runtime. Grant the release job input object read access and write-once object creation for the release path. Restrict writers to trusted maintainers and release automation because the calibrator is a Python pickle. The runtime reads the artifacts. Each candidate uses its own prefix and each upload requires an absent destination object. The final object is `model/model-gate.json`. The server checks the gate, release ID and file hashes before loading. Reuse of an allocated release ID fails, including after an interrupted publication. Retry with a fresh ID. The prior release remains usable at its original prefix.

## Collect the deployment evidence

Record the Actions run URL, source fingerprint, release ID, passing gate, and the public proposal response showing the same model version. The gate report for real LPC records is generated after authorized training. The bundled historical metrics and local fixture test runs do not establish a live release. For cluster rollout and recovery commands see [the deployment guide](MS5_GKE.md).

[Google Cloud CLI copy and write preconditions](https://cloud.google.com/sdk/gcloud/reference/storage/cp) · [Cloud Storage object versions](https://cloud.google.com/storage/docs/using-versioned-objects)
