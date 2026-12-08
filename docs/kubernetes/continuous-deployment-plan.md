# Continuous deployment implementation plan for LandmarkersAI

**Status: CD is not implemented.** The repository has manual GKE deployment scripts, reusable application CI, and release-bundle tooling. Those are inputs for CD; they do not form a GitHub-to-production deployment pipeline. This plan describes the work to build that pipeline. It does not authorize opening the public site or changing cloud resources.

## What we are building

A maintainer manually starts a **Deploy app** workflow for a commit on `main`. GitHub runs application CI for that exact commit, authenticates to Google Cloud without a service-account key, publishes the four app images, saves their immutable digests in one release bundle, and deploys that bundle to the **existing** GKE application after production approval. The workflow verifies the HTTPS result and records what it deployed.

The first version is manual. Ordinary pushes and pull requests run CI but do not publish or deploy. The deploy workflow never creates a cluster, opens a closed Gateway, changes Cloudflare, trains a model, or publishes a RAG snapshot.

## Starting point

| Already in the repository | Still needed for CD |
| --- | --- |
| [App CI](../../.github/workflows/ci.yaml) can be called by another workflow and reports a `verified_sha` after its jobs pass. [Model CI](../../.github/workflows/model-ci.yaml) is separate. A manual [Deploy app entry point](../../.github/workflows/deploy-app.yaml) now calls App CI and checks the release SHA, but has no publish or deploy job. | Prove that entry point on GitHub, then add publishing and deployment in later tasks. |
| [Image publisher](../../deployment/scripts/push-gke-images.sh) builds/pushes four images and writes a [release bundle](../../deployment/scripts/release-bundle.py) containing their digests. | A GitHub publish job that runs it and retains the bundle as a workflow artifact. |
| [Normal GKE deploy](../../deployment/scripts/deploy-gke.sh) applies workloads from a matching bundle only when the public application already exists. [Reopen](../../deployment/scripts/reopen-gke.sh) and [cluster bootstrap](../../deployment/scripts/create-gke.sh) are separate operator commands. | A GitHub deploy job that downloads the **same** bundle, runs the normal deploy command, and verifies the result. |
| A pinned [deployment toolchain](../../deployment/toolchain.Dockerfile) and a read-only [OIDC smoke workflow](../../.github/workflows/deployment-toolchain-oidc.yaml) exist. The dedicated Google OIDC provider, deploy service account, and scoped IAM/Kubernetes grants are created by [setup-github-oidc.sh](../../deployment/scripts/setup-github-oidc.sh). | Set the two GitHub repository variables and run the OIDC smoke workflow from `main`. The protected `production` environment belongs to task 4. |

The earlier all-in-one draft workflow was removed. The current `deploy-app.yaml` is only the entry point for task 1; it cannot publish images or deploy anything.

## Implementation tasks, in order

### 1. Create the workflow entry point

Add `.github/workflows/deploy-app.yaml` with **manual dispatch only**. Permit runs only from `main`. Its first job calls `.github/workflows/ci.yaml`; later jobs depend on that job and compare its `verified_sha` to the commit checked out for publishing and deployment. Reject a run if `main` has moved to a newer commit.

**Implemented locally:** the workflow has no Google credentials and no publish or deploy command. It skips CI for a non-`main` dispatch and fails the source-verification job; on `main`, it requires successful App CI, a matching `verified_sha`, and that `main` has not advanced. The GitHub run is still pending. This establishes the trigger and the rule that only CI-approved source can become a release.

### 2. Give GitHub keyless Google Cloud access

Create a dedicated GitHub Workload Identity Federation provider restricted to this repository and the intended branch/ref. Create a deployment service account with the permissions needed to push to the existing Artifact Registry repository and update the existing GKE application. Scope its Kubernetes permissions to the `landmarkers` namespace and the resources the scripts apply. This identity is separate from the Workload Identity used by pods.

Configure repository variables `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOY_SERVICE_ACCOUNT`. Run the existing `deployment-toolchain-oidc.yaml` smoke workflow from `main` to confirm that the pinned toolchain can exchange a GitHub OIDC token for Google credentials. Do not add a JSON service-account key.

**Google Cloud side implemented:** `bash deployment/scripts/setup-github-oidc.sh` created pool `landmarkers-github`, provider `github-main`, and `landmarkers-github-cd@apcomp-215-508000.iam.gserviceaccount.com`. The provider accepts only this repository's `main` ref and the OIDC smoke or deploy workflow. Artifact Registry writer is scoped to the existing `landmarkersai` repository; project roles are read-only; Kubernetes write access is scoped to the `landmarkers` namespace. Read-back confirmed the provider restrictions and grants, and no user-managed service-account key exists. **GitHub side pending:** set the two repository variables to the values printed by the script, merge the workflow changes into `main`, and dispatch the smoke workflow. The OIDC exchange cannot be claimed complete before that run succeeds.

### 3. Add publishing, with no Kubernetes changes

Add a publish job after CI. It authenticates with OIDC, runs `deployment/scripts/push-gke-images.sh` inside the pinned toolchain, and uploads `var/kubernetes/release-bundle.json` as an artifact named for the source SHA. The bundle must contain exactly the four immutable image digests, the source SHA, and the reviewed model, RAG, and schema selection. The deploy job must never rebuild images.

Make this job runnable **without** the deploy job so the first image publication can be proved while the public site remains closed. Decide and set artifact retention long enough to support rollback. The script's timestamp tags and four full rebuilds are acceptable for the first release; Cheese-style content hashes are a later optimization.

### 4. Add the protected deploy job

Add a job that depends on successful CI and publishing, downloads that run's exact release bundle, and targets a GitHub `production` environment with required reviewers. Use a shared `gcp-deploy` concurrency group with `cancel-in-progress: false` so two releases cannot change Google Cloud concurrently.

Before applying anything, verify the bundle's source SHA and reviewed lock/schema hashes; the existing project, cluster, namespace, Gateway, and HTTPRoute; the named global address `landmarkers-gke-ip`; an `ACTIVE` certificate and the expected certificate map; and public A/CNAME records. The A record must match the address resource's **queried** IP, not an IP hard-coded in the workflow. A missing Gateway means the site is intentionally closed: fail without reopening it.

Run only `deployment/scripts/deploy-gke.sh` for the rollout. Then run `verify-gke.py` against `https://landmarkersai.com/` using the downloaded bundle. Record the source SHA, four digests, model/RAG/schema pins, hostname, and result in the workflow summary. Do not put proposal or chat response text in logs.

### 5. Run the first release deliberately

First prove the publish-only path and review the downloaded bundle. When the operator chooses to expose the site, use the separate `reopen-gke.sh --confirm-reopen landmarkersai.com` command; CD must not call it. Then start the manual `Deploy app` workflow on `main` and approve its `production` job. Confirm the workflow's SHA and digests match the deployed workloads and the HTTPS verification passes.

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
