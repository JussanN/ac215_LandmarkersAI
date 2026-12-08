# Continuous deployment implementation plan for LandmarkersAI

**Status: manual publishing and deployment are implemented locally; GitHub approval setup and the first release are pending.** The workflow runs application CI, publishes a release bundle, and can update the existing public application after a protected production approval. It does not authorize opening the public site.

## What we are building

A maintainer manually starts a **Deploy app** workflow for a commit on `main`. GitHub runs application CI for that exact commit, authenticates to Google Cloud without a service-account key, publishes the four app images, saves their immutable digests in one release bundle, and deploys that bundle to the **existing** GKE application after production approval. The workflow verifies the HTTPS result and records what it deployed.

The first version is manual. Ordinary pushes and pull requests run CI but do not publish or deploy. The deploy workflow never creates a cluster, opens a closed Gateway, changes Cloudflare, trains a model, or publishes a RAG snapshot.

## Starting point

| Already in the repository | Still needed for CD |
| --- | --- |
| [App CI](../../.github/workflows/ci.yaml) reports a `verified_sha` after its jobs pass. [Model CI](../../.github/workflows/model-ci.yaml) is separate. The manual [Deploy app workflow](../../.github/workflows/deploy-app.yaml) calls App CI and checks the release SHA. | Prove the publish-only path on GitHub before attempting deployment. |
| [Image publisher](../../deployment/scripts/push-gke-images.sh) builds/pushes four images and writes a [release bundle](../../deployment/scripts/release-bundle.py) containing their digests. A GitHub publish job now runs it in the pinned toolchain and retains the bundle for 90 days. | Run the publish job on `main` and review the downloaded bundle. |
| [Normal GKE deploy](../../deployment/scripts/deploy-gke.sh) applies workloads from a matching bundle only when the public application already exists. The GitHub deploy job downloads the **same** bundle, runs that command, and verifies the result. [Reopen](../../deployment/scripts/reopen-gke.sh) and [cluster bootstrap](../../deployment/scripts/create-gke.sh) are separate operator commands. | Configure required reviewers on GitHub's `production` environment, then prove a release when the operator chooses to reopen the site. |
| A pinned [deployment toolchain](../../deployment/toolchain.Dockerfile) and a read-only [OIDC smoke workflow](../../.github/workflows/deployment-toolchain-oidc.yaml) exist. The dedicated Google OIDC provider, deploy service account, and scoped IAM/Kubernetes grants are created by [setup-github-oidc.sh](../../deployment/scripts/setup-github-oidc.sh). The [OIDC smoke run](https://github.com/JussanN/ac215_LandmarkersAI/actions/runs/48095764913) succeeded on `main`. | The protected `production` environment belongs to task 4. |

The earlier all-in-one draft workflow was removed. The current `deploy-app.yaml` can publish images and a bundle with the deploy input off, or deploy that same bundle after GitHub environment approval and preflight checks.

## Implementation tasks, in order

### 1. Create the workflow entry point

Add `.github/workflows/deploy-app.yaml` with **manual dispatch only**. Permit runs only from `main`. Its first job calls `.github/workflows/ci.yaml`; later jobs depend on that job and compare its `verified_sha` to the commit checked out for publishing and deployment. Reject a run if `main` has moved to a newer commit.

**Implemented:** the workflow skips CI for a non-`main` dispatch and fails source verification; on `main`, it requires successful App CI, a matching `verified_sha`, and that `main` has not advanced. The publish job rechecks the source before pushing images. This establishes the trigger and the rule that only CI-approved source can become a release.

### 2. Give GitHub keyless Google Cloud access

Create a dedicated GitHub Workload Identity Federation provider restricted to this repository and the intended branch/ref. Create a deployment service account with the permissions needed to push to the existing Artifact Registry repository and update the existing GKE application. Scope its Kubernetes permissions to the `landmarkers` namespace and the resources the scripts apply. This identity is separate from the Workload Identity used by pods.

Configure repository variables `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOY_SERVICE_ACCOUNT`. Run the existing `deployment-toolchain-oidc.yaml` smoke workflow from `main` to confirm that the pinned toolchain can exchange a GitHub OIDC token for Google credentials. Do not add a JSON service-account key.

**Complete:** `bash deployment/scripts/setup-github-oidc.sh` created pool `landmarkers-github`, provider `github-main`, and `landmarkers-github-cd@apcomp-215-508000.iam.gserviceaccount.com`. The provider accepts only this repository's `main` ref and the OIDC smoke or deploy workflow. Artifact Registry writer is scoped to the existing `landmarkersai` repository; project roles are read-only; Kubernetes write access is scoped to the `landmarkers` namespace. Read-back confirmed the provider restrictions and grants, and no user-managed service-account key exists. The repository variables are set, and the [keyless smoke workflow succeeded](https://github.com/JussanN/ac215_LandmarkersAI/actions/runs/48095764913).

### 3. Add publishing, with no Kubernetes changes

Add a publish job after CI. It authenticates with OIDC, runs `deployment/scripts/push-gke-images.sh` inside the pinned toolchain, and uploads `var/kubernetes/release-bundle.json` as an artifact named for the source SHA. The bundle must contain exactly the four immutable image digests, the source SHA, and the reviewed model, RAG, and schema selection. The deploy job must never rebuild images.

Make this job runnable **without** the deploy job so the first image publication can be proved while the public site remains closed. Decide and set artifact retention long enough to support rollback. The script's timestamp tags and four full rebuilds are acceptable for the first release; Cheese-style content hashes are a later optimization.

**Implemented locally:** the publish job waits for App CI and source verification, rechecks `main`, authenticates with OIDC, runs the existing publisher inside the pinned toolchain, verifies the bundle, and uploads `release-bundle-<source SHA>` with 90-day retention. It shares the non-cancelling `gcp-deploy` concurrency group with deployment. Its first GitHub run and bundle review are pending. Leave `deploy_to_production` off to run while the public site remains closed.

### 4. Add the protected deploy job

Add a job that depends on successful CI and publishing, downloads that run's exact release bundle, and targets a GitHub `production` environment with required reviewers. Use a shared `gcp-deploy` concurrency group with `cancel-in-progress: false` so two releases cannot change Google Cloud concurrently.

Before applying anything, verify the bundle's source SHA and reviewed lock/schema hashes; the existing project, cluster, namespace, Gateway, and HTTPRoute; the named global address `landmarkers-gke-ip`; an `ACTIVE` certificate and the expected certificate map; and public A/CNAME records. The A record must match the address resource's **queried** IP, not an IP hard-coded in the workflow. A missing Gateway means the site is intentionally closed: fail without reopening it.

Run only `deployment/scripts/deploy-gke.sh` for the rollout. Then run `verify-gke.py` against `https://landmarkersai.com/` using the downloaded bundle. Record the source SHA, four digests, model/RAG/schema pins, hostname, and result in the workflow summary. Do not put proposal or chat response text in logs.

**Implemented locally:** `deploy_to_production` defaults to false. When selected, the deploy job waits for CI and publishing, targets the `production` environment, requires that environment to have reviewers configured, rechecks the approved SHA against current `main`, downloads this run's SHA-named bundle, and validates it before authenticating. It runs only `deploy-gke.sh` for the rollout, then `verify-gke.py` with the downloaded bundle. The verifier checks all four live Deployment digests and private/public application behavior. The job records the release pins and outcome in its summary, including failures after bundle validation. Both cloud-changing jobs use `gcp-deploy` with `cancel-in-progress: false`. **GitHub setup still required:** create the `production` environment with required reviewers before selecting the deploy input. The first protected run is pending.

### 5. Run the first release deliberately

First prove the publish-only path with `deploy_to_production` off and review the downloaded bundle. When the operator chooses to expose the site, use the separate `reopen-gke.sh --confirm-reopen landmarkersai.com` command; CD must not call it. Then start the manual `Deploy app` workflow on `main` with `deploy_to_production` on and approve its `production` job. Confirm the workflow's SHA and digests match the deployed workloads and the HTTPS verification passes.

Rehearse a full-bundle rollback before adding any commit-triggered deployment. A rollback uses the prior bundle **and its matching source checkout and schema/config**; a single Kubernetes `rollout undo` does not restore the whole release.

## Why the Cheese-app-v4 reference matters

Use the sibling repository's shape: **reusable CI → publish immutable images → render release manifests → deploy → verify**. Reuse one checked-in deploy command locally and in GitHub. Keep the non-cancelling `gcp-deploy` queue and separate app releases from model/artifact publication.

Adapt the implementation to this project: four services, an HTTPS hostname, a pinned Vertex model and RAG snapshot, and an existing `gcloud`-managed cluster. Cheese uses a long-lived JSON service-account key and Pulumi stacks; use GitHub OIDC here and keep the existing scripts as resource owners. Do not add Pulumi as a second owner of the live address, certificate, registry, or cluster.

## Production resource boundary

| Long-lived resources to retain | Resources managed separately from app CD |
| --- | --- |
| Cloudflare DNS, global address `landmarkers-gke-ip`, Certificate Manager certificate/map, Artifact Registry repository, model, and RAG publication. | The GKE cluster, namespace, Gateway/HTTPRoute, pod identities, and four application Deployments. Bootstrap, intentional shutdown, and public reopening are operator actions. |

The target project is `apcomp-215-508000`, cluster `landmarkers` in `us-central1-a`, namespace `landmarkers`, registry `us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai`, and hostname `landmarkersai.com`. These values come from the reviewed [production release lock](../../deployment/releases/production/release-lock.yaml). Recheck live resource state before a rollout. The reserved address **name** is stable; its observed IP is not a deployment constant. `www.landmarkersai.com` is not configured.

## Later work

- Add content-derived image tags after mapping shared build dependencies, so unchanged services need not rebuild or restart.
- Add a lighter every-release health check and explicit Gateway/backend health evidence; reserve live proposal/chat calls for the chosen release policy.
- Retain prior bundles and registry digests for the chosen rollback period and rehearse restoration.
- Decide whether to add Cheese's `/deploy-app` commit marker after manual releases and rollback are reliable.
- Decide separately on login, rate limiting, HTTP-to-HTTPS redirect, and `www` support.
