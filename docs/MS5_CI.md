# GitHub Actions for Milestone 5

Open **Actions → MS5 test and release**. Every pull request runs three independent checks. All three must pass before a release can start. In the `main` branch ruleset, select **MS5 required checks** as the required status check. The archived MS4 workflow still runs on its historical MS4 branch names.

| Check | What it exercises | Evidence |
| --- | --- | --- |
| Container tests | The actual Docker environments for Research Desk, orchestrator, resolver, RAG, classifier, training and the team's optional data-runner. Test containers run without external networking. | One Actions log per image |
| Backend line coverage | Service and shared backend modules, including HTTP, retrieval, preparation and prediction code. The run fails below 70% of executable lines. | `backend-line-coverage-*` includes a report of missed functions and lines |
| Public API integration | A browser-style request crosses real HTTP between the application processes, with local fixtures standing in for external dependencies. | `Public API integration` log |

The final cloud rollout exercises the public deployment with live provider access. An archive of the system from an earlier milestone can contain other Dockerfiles, such as the older static UI and the example pipeline runner. The MS5 matrix follows the images used in this release.

## Run the same checks from WSL or Linux

Start at the repository root. Install Python 3.12, Docker Engine with Compose v2 and Bash. Each `image.sh` command builds an image and runs its tests. Running one service at a time keeps the first failure easy to locate.

```bash
bash scripts/ms5_ci/image.sh research-desk
(
  set -e
  for service in orchestrator property-resolver rag-service classifier trainer data-runner; do
    bash scripts/ms5_ci/image.sh "$service"
  done
)
python3 -m unittest discover -s deploy/ms5 -v
bash scripts/ms5_integration/run.sh
python3.12 -m venv .venv/ms5-checks
source .venv/ms5-checks/bin/activate
python -m pip install -r scripts/ms5_coverage/requirements.txt
bash scripts/ms5_coverage/run.sh
```

Inspect `var/ms5/coverage/gaps.md` for the least-tested functions and `coverage.txt` for exact missing lines. Software package downloads happen while building the images. Keep the live dataset, model and personal credentials outside your checkout.

## Configure the release

Run the one-time GKE and GitHub OIDC setup in [MS5_GKE.md](MS5_GKE.md). Use `main` as the GitHub default branch. The release workflow requests a short-lived identity only for `main` jobs after the required checks. Pull requests run without GCP credentials. Keep the provider trust restricted to the team's repository and `refs/heads/main`.

| GitHub Actions repository variable | Value to use |
| --- | --- |
| `GCP_PROJECT` | GCP project with the GKE cluster and Artifact Registry repository |
| `GCP_REGION`, `GAR_REPOSITORY` | Artifact Registry region and Docker repository name |
| `GKE_CLUSTER`, `GKE_LOCATION` | Regional Autopilot cluster name and region |
| `GCP_WIF_PROVIDER` | Full `projects/NUMBER/locations/global/workloadIdentityPools/POOL/providers/PROVIDER` resource name |
| `GCP_DEPLOY_SA` | Email of the service account trusted by the GitHub provider |
| `PREPARED_DATA_URI` | Team GCS prefix containing `lpc_permits.csv` and `lpc_buildings.csv` |
| `MODEL_RELEASE_ROOT` | Writable GCS prefix for versioned candidate artifacts and reports |
| `LIVE_CONFIG_JSON` | Optional JSON object with supported live settings described in the GKE guide |

```bash
gh variable list
gh run list --workflow ms5.yml --limit 5
```

## Trigger and verify a release

1. Merge the tested feature branch into `main`. The workflow checks the commit and the GCS generations of both prepared data objects. It trains and validates the classifier, publishes five tested runtime images, updates GKE, and sends a public analysis request. A failed model gate blocks image publication and cluster changes. See the metrics and thresholds in [MS5_MODEL.md](MS5_MODEL.md).
2. A daily check at 06:17 UTC detects new data even when nobody pushes code. GitHub can delay scheduled jobs. Unchanged data and code skip training and rollout. Teams publishing a data release can also send the event below after both prepared objects have finished uploading. The event reads the actual generations from GCS.
3. For each accepted release, open the model-gate and cluster-rollout artifacts in the Actions run. The classifier deployment records the tested commit and source hash only after the public check passes. Keep that run URL with the showcase evidence.

```bash
# Optional immediate check after publishing a prepared data release.
gh api --method POST 'repos/{owner}/{repo}/dispatches' -f event_type=ms5-data-ready

# Start a fresh release from the current main commit, including a fresh model run.
gh workflow run ms5.yml --ref main
gh run list --workflow ms5.yml --limit 5
gh run watch RUN_ID --exit-status
```

A candidate or registry upload can fail after creating some immutable artifacts. After fixing the cause, use **Run workflow** on `main` to allocate a fresh release ID. Review `Public API integration` or `cluster-rollout-*` when the UI works locally but the cloud check fails. Access or permission failures identify the Google or Kubernetes operation in the corresponding job log.

Workflow and authentication details are documented by [GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows), [Google Cloud authentication](https://github.com/google-github-actions/auth) and [GKE credentials](https://github.com/google-github-actions/get-gke-credentials).
