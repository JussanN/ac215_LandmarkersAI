# Final project: one-day step-by-step plan

## What is already done

- Kubernetes manifests and scripts exist for kind and GKE. A prior GKE scaling log exists at `docs/evidence/milestone5/gke-scale-20261203T033445Z.txt`.
- PR CI builds the four app images and runs their backend/API tests. Model-serving tests run in a separate workflow. The current coverage gate is **50%**, not the required 70%.
- App CD now enters CI → publish → deploy on every main push. Commit `1b3a5a7` reached the GKE deploy job, which failed at Kubernetes authentication before applying workloads. A toolchain credential fix is local and awaiting a new run.
- The Vertex pipeline prepares data, trains, and writes evaluation metrics. Retraining is manual; model deployment has no metric gate and creates a new endpoint rather than updating the app's pinned model.

## Execute in this order

**Evidence location:** Put every new log, screenshot, report, and evidence index under `docs/evidence/milestone5/`. The existing scaling log is already there.

### 1. Capture scaling evidence for the final submission — complete

The new run and manual scale-down are recorded in `docs/evidence/milestone5/gke-scale-20261209T024303Z.txt`. The script stopped after reaching two replicas because its release bundle had a different Git SHA. The earlier complete 1 → 2 → 1 run is in `docs/evidence/milestone5/gke-scale-20261203T033445Z.txt`. Both are indexed in `docs/evidence/milestone5/README.md`; no further scaling run is needed for this step.

### 2. Make main merges deploy — trigger complete; rollout pending

1. Done: commit `1b3a5a7` removed the `/deploy-app` message gate, and the main push entered the GKE deploy job.
2. Pending: publish the `gke-gcloud-auth-plugin` credential fix, let the new main run finish, and record its **Deploy app** Actions URL plus deployed SHA in `docs/evidence/milestone5/README.md`. Do not present the failed `1b3a5a7` run as a deployed release.

### 3. Finish CI and measure coverage (about 3 hours)

1. **TODO: Make Model CI a required release gate.** Add a reusable Model CI job to `deploy-app.yaml` and make release publication depend on its success, so a failing model-serving suite blocks GKE deployment. Add `data/ingestion/tests`, `data/preparation/tests`, and `modeling/tests` to CI. Run the unit suite in each active image and list any retired image excluded from the claim. Keep the existing PR API integration suites.
2. Run coverage for Property Resolver, RAG, Orchestrator, Research Desk, model serving, and other API/backend Python modules. Save `term-missing` or JSON reports with covered/missed line counts in `docs/evidence/milestone5/`.
3. Add tests for the largest missed functions, especially API error paths. Once the measured scopes pass, change each `--cov-fail-under=50` to `70`, update CI's displayed targets, and update `README.md`. Record modules/functions still lacking tests and their missed lines in `docs/evidence/milestone5/README.md`.
4. Make all Step 3 workflow and test edits before triggering another long CI run. Record that one PR run's unit, model, API integration, and coverage results in `docs/evidence/milestone5/README.md`, with measured percentages and remaining uncovered functions.

### 4. Add the smallest safe ML automation (about 2–3 hours)

1. Add one ML GitHub Actions workflow triggered by ML/data code changes on `main`, `workflow_dispatch`, and a daily schedule to pick up newly published data. Reuse `ml-workflow/run_pipeline.sh` for preparation → processing → training/evaluation. Record the trigger, data version/manifest, and pipeline run ID in `docs/evidence/milestone5/README.md`.
2. Add a script that reads the **new run's** `evaluation_summary.json` and exits nonzero for missing/nonfinite metrics or any of: `validation_pr_auc < 0.30`, `development_test_pr_auc < 0.30`, `development_test_commission_recall < 0.55`. The checked-in prototype reports 0.367, 0.359, and 0.620 respectively. Document that 2025 is a development test, not an untouched holdout. Test one passing and one failing fixture.
3. Only after a passing gate, register/deploy the model to the **existing** Vertex endpoint, test `/predict`, update the app's reviewed production model pin, and run the existing app deployment. Save the new run's metrics, gate result, endpoint/model version, and prediction result under `docs/evidence/milestone5/`. `model-deploy/deploy_model.py` currently creates a new endpoint, so its current command is insufficient for this step. If this endpoint/pin handoff cannot be completed today, keep promotion manual and report automatic deployment as **partial**.

### 5. Package proof (final hour)

Finish `docs/evidence/milestone5/README.md` using this checklist:

| Objective | Evidence needed | Explicitly requested? |
| --- | --- | --- |
| Kubernetes deployment and scaling | Kubernetes rollout/deployed state; scale 1 → 2 → 1 commands plus Ready counts in the log or screenshots. The tracked `gke-scale-20261203T033445Z.txt` already supplies scaling proof. | **Yes** for scaling screenshots or logs. Deployment must also be demonstrated. |
| CI unit tests in every active container and PR API integration tests | Relevant GitHub Actions run links/results, plus the workflow files showing PR triggers and tested images. | No specified evidence format; needed to demonstrate the pipeline ran. |
| Main-merge app deployment | Main-push Deploy app run, successful rollout/HTTPS result, and deployed commit SHA. | No specified evidence format; needed to demonstrate deployment happened. |
| At least 70% API/backend line coverage and testing gaps | Coverage report with measured line percentages; list of untested modules/functions. | **Yes**: threshold and documentation of gaps are explicit. |
| ML preprocessing, training, and evaluation | Vertex pipeline run ID, data manifest/version, and evaluation artifact. | No specified evidence format; needed to demonstrate the workflow ran. |
| Automatic retraining and gated model deployment | Triggering event, new-run metrics, documented thresholds, pass/fail gate result, and deployed model/endpoint plus prediction result. | Thresholds and metrics documentation are explicit; run/deployment records demonstrate automation. |

Mark each objective **met**, **partial**, or **unverified** based on the evidence. Do not create another evidence directory.

**If time runs short:** finish steps 1–3 and document step 4 honestly.
