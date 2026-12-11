# Final project: one-day step-by-step plan

## What is already done

- Kubernetes manifests and scripts exist for kind and GKE. The scaling log at `docs/evidence/milestone5/gke-scale-20261209T024303Z.txt` records a 1 → 2 → 1 replica change and Ready counts.
- PR CI builds the four app images and runs their backend/API tests. Model-serving tests run in a separate workflow that also gates app releases. The configured coverage gate is **70%** for the measured serving scopes; PR #22 merged these changes into `main`.
- App CD now enters CI → publish → deploy on every main push. The first run (`1b3a5a7`) failed at Kubernetes authentication; the OIDC credential fix was pushed as `f433e9a`, and its deploy run succeeded per the project owner.
- The Vertex pipeline prepares data, trains, and writes evaluation metrics. Retraining is manual; model deployment has no metric gate and creates a new endpoint rather than updating the app's pinned model.

## Execute in this order

**Evidence location:** Put every new log, screenshot, report, and evidence index under `docs/evidence/milestone5/`.

### 1. Capture scaling evidence for the final submission — complete

The scale-up and manual scale-down are recorded in `docs/evidence/milestone5/gke-scale-20261209T024303Z.txt`. The script stopped after reaching two replicas because its release bundle had a different Git SHA; the manual command restored one Ready pod. The evidence index states this limitation. No further scaling run is needed for the replica-count requirement.

### 2. Make main merges deploy — complete

Commit `1b3a5a7` removed the `/deploy-app` message gate. Commit `f433e9a` fixed the toolchain's GKE CLI authentication, and the project owner reported a successful **Deploy app** run for that main commit. The commit checks link and status are recorded in `docs/evidence/milestone5/README.md`.

### 3. Finish CI and measure coverage — complete

1. PR #22 made Model CI a required app-release gate, added ingestion, preparation, and modeling unit suites, and retained the PR API integration suites. The retired `services/ui` image is excluded from the active serving image claim.
2. The five production-image serving scopes passed local unit and integration suites with 70% coverage gates. JSON reports in `docs/evidence/milestone5/` list covered and missed lines; the evidence index lists the largest remaining untested functions.
3. Orchestrator API error-path tests were added, CI targets and `README.md` were updated to 70%, and PR #22 merged into `main` as `1e15c43`. The project owner reports that the GitHub Actions tests passed. The private run's exact URL and CI-reported percentages were not independently retrieved; the evidence index links the PR and records local image measurements.

### 4. Add the smallest safe ML automation (about 2–3 hours)

1. Add one ML GitHub Actions workflow triggered by ML/data code changes on `main` or `workflow_dispatch`. Check the LPC permit and building source versions first; skip the Vertex pipeline when neither has changed. There is no daily schedule. Reuse `ml-workflow/run_pipeline.sh` for preparation → processing → training/evaluation only after a data change. Record the trigger, data version/manifest, and pipeline run ID in `docs/evidence/milestone5/README.md`.
2. Add a script that reads the **new run's** `evaluation_summary.json` and exits nonzero for missing/nonfinite metrics or any of: `validation_pr_auc < 0.30`, `development_test_pr_auc < 0.30`, `development_test_commission_recall < 0.55`. The checked-in prototype reports 0.367, 0.359, and 0.620 respectively. Document that 2025 is a development test, not an untouched holdout. Test one passing and one failing fixture.
3. Only after a passing gate, register/deploy the model to the **existing** Vertex endpoint, test `/predict`, update the app's reviewed production model pin, and run the existing app deployment. Save the new run's metrics, gate result, endpoint/model version, and prediction result under `docs/evidence/milestone5/`. `model-deploy/deploy_model.py` currently creates a new endpoint, so its current command is insufficient for this step. If this endpoint/pin handoff cannot be completed today, keep promotion manual and report automatic deployment as **partial**.

### 5. Measure and raise frontend and data science pipeline coverage

1. Define the active line-coverage scopes before measuring: JavaScript in `services/research_desk/ui/`, and Python in `data/ingestion/`, `data/preparation/`, `modeling/`, and `ml-workflow/`. Exclude the retired `services/ui/` frontend and generated files; document any other exclusions. Report each scope separately so well-tested services cannot hide a weak frontend or pipeline.
2. Add tests for the active frontend's proposal submission, result rendering, chat, and API failure states. Instrument its JavaScript with a Node or browser coverage runner, save a line-coverage report, and require at least 70% of the active frontend scope in pull request CI.
3. Run `pytest-cov` for ingestion, preparation, modeling, and ML workflow preprocessing, training, and evaluation modules. Add tests for the largest missed functions, including invalid inputs and failed pipeline stages. Require at least 70% line coverage for each defined Python scope in pull request CI; keep performance-metric promotion checks from Step 4 separate from code coverage.
4. Save the frontend and pipeline coverage reports, covered and missed line counts, remaining untested functions, and a passing CI run link under `docs/evidence/milestone5/`. Update `README.md` with the test commands and scope exclusions. This extends the project's 70% target to frontend and data science code; the milestone explicitly requires that threshold for API/backend code and encourages frontend and notebook coverage.

### 6. Final README pass and dead-code cleanup

1. Update the root `README.md` after the implementation is final. Check the prerequisites, local setup, deployment and rollback commands, API and UI usage examples, test and coverage commands, current architecture, and known limitations against the actual code and workflows. Link the Milestone 5 evidence index and the public app.
2. Inventory candidate dead code and unused files, including the retired `services/ui/` frontend, old service prototypes, sample outputs, and superseded scripts. Check imports and references in application code, Dockerfiles, Compose, GitHub Actions, deployment manifests, and documentation before removing a file. Preserve release inputs, tracked artifacts, and Milestone 5 evidence that current workflows or the submission need.
3. Remove confirmed unused files and references, then rerun the affected tests, coverage gates, lint checks, and an app smoke test. Record any intentional legacy files and remaining cleanup limits in the README or evidence index.

### 7. Package proof (final hour)

Finish `docs/evidence/milestone5/README.md` using this checklist:

| Objective | Evidence needed | Explicitly requested? |
| --- | --- | --- |
| Kubernetes deployment and scaling | Kubernetes rollout/deployed state; scale 1 → 2 → 1 commands plus Ready counts in the log or screenshots. The `gke-scale-20261209T024303Z.txt` log supplies scaling proof. | **Yes** for scaling screenshots or logs. Deployment must also be demonstrated. |
| CI unit tests in every active container and PR API integration tests | Relevant GitHub Actions run links/results, plus the workflow files showing PR triggers and tested images. | No specified evidence format; needed to demonstrate the pipeline ran. |
| Main-merge app deployment | Main-push Deploy app run, successful rollout/HTTPS result, and deployed commit SHA. | No specified evidence format; needed to demonstrate deployment happened. |
| At least 70% API/backend line coverage and testing gaps | Coverage report with measured line percentages; list of untested modules/functions. | **Yes**: threshold and documentation of gaps are explicit. |
| At least 70% active frontend and data science pipeline line coverage | Separate frontend and Python pipeline reports, missed functions, CI results, and documented scope exclusions. | Project target extending the required API/backend threshold; frontend and notebook coverage is encouraged by the milestone. |
| ML preprocessing, training, and evaluation | Vertex pipeline run ID, data manifest/version, and evaluation artifact. | No specified evidence format; needed to demonstrate the workflow ran. |
| Automatic retraining and gated model deployment | Triggering event, new-run metrics, documented thresholds, pass/fail gate result, and deployed model/endpoint plus prediction result. | Thresholds and metrics documentation are explicit; run/deployment records demonstrate automation. |
| Final README and repository cleanup | README links and commands match the final implementation; removed files have no active references; affected checks pass. | README content is explicitly required; cleanup supports a modular submission. |

Mark each objective **met**, **partial**, or **unverified** based on the evidence. Do not create another evidence directory.

**If time runs short:** finish steps 1–3 and document any incomplete work in steps 4–6 honestly, with measured results and remaining gaps.
