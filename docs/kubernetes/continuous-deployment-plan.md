# Continuous deployment plan for LandmarkersAI

**Status:** proposal only, 2026-12-04. No workflow, cluster, IAM, or DNS change is part of this document.

## Goal and reference pattern

Use the operating pattern in the sibling `cheese-app-v4` repository: a deployment is requested explicitly on `main` (its `/deploy-app` commit marker or **Run workflow**), the same CI checks run first, images are published with immutable references, and a serialized job deploys to GKE and waits for rollouts. Keep application deployment separate from model and data publication.

Cheese implements this in `.github/workflows/ci.yml`, `.github/workflows/deploy-app.yml`, `.github/workflows/ml-pipeline.yml`, `src/deployment/scripts/deploy-app.sh`, `src/deployment/scripts/deploy-k8s.sh`, and `src/deployment/deploy_images/__main__.py`. Its image Pulumi stack computes a content hash for each service and exports digest-pinned references; its deploy script builds a generated Kustomize overlay and waits for workloads and Gateway. Its deployment job shares a `gcp-deploy` concurrency group with the ML job. These are useful behavior patterns, not files to copy verbatim.

LandmarkersAI already has GKE, Kustomize, image push, identity, rollout, verification, and shutdown scripts under `deployment/`. Reuse and adapt those scripts. Introducing Pulumi only for deployment would create a second owner for the same cluster and resources; it is not needed for this proposal. Cheese also uses a long-lived service-account JSON key; plan a GitHub-to-Google federated identity for this repo instead.

## Current state that affects CD

| Area | Observed state | CD consequence |
| --- | --- | --- |
| CI | [`.github/workflows/ci.yaml`](../../.github/workflows/ci.yaml) runs on pushes and PRs, but has no `workflow_call`. Its lint job can push automatic formatting commits. | Make CI callable, or provide another exact-SHA gate. Prefer callable CI. Stop CI from changing the commit being evaluated; formatting should fail with an actionable diff. |
| Images | [`push-gke-images.sh`](../../deployment/scripts/push-gke-images.sh) builds and pushes all four images with a timestamp tag, resolves digests, and writes an ignored overlay and digest list. | A runner can reuse the build logic, but the release manifest must survive between jobs and be tied to one Git SHA. Deploy by digests, never by a mutable tag alone. |
| Release inputs | [`check-release.py`](../../deployment/scripts/check-release.py) requires ignored `var/kubernetes/release-lock.yaml` and the verified classifier schema file. [`deploy-gke.sh`](../../deployment/scripts/deploy-gke.sh) also requires the ignored generated overlay. | A clean runner cannot deploy today. Define a reviewed source and integrity checks for every release input before enabling CD. |
| Runtime | Four Deployments, one Research Desk Gateway, pinned Vertex model/schema and RAG snapshot, GKE workload identity. | Preserve the four-service topology and pins. Do not silently rebuild the model, republish the RAG index, or update their identifiers as part of an app deployment. |
| Infrastructure | The Stage 4 cluster and former public IP were removed. [`undeploy-gke.sh`](../../deployment/scripts/undeploy-gke.sh) is the teardown path. The HTTPS domain is `landmarkersai.com`. | A normal code push must never recreate the cluster, reserve a public IP, or expose a Gateway. Provisioning/reopening is a separate operator action. |

## Proposed workflow

1. **Request a release.** On `main`, accept an explicit `/deploy-app` commit marker, matching Cheese, or a manual `workflow_dispatch` for a selected `main` SHA. Start with manual dispatch only while the cluster is intentionally offline; enable the marker after the first controlled redeploy. Ignore PRs and untrusted branches for cloud deployment.
2. **Run CI for the exact SHA.** Add `workflow_call` to the existing CI workflow and call it as a prerequisite of deployment. Make lint read-only and add the Research Desk production image to the build gate. Run the existing service tests plus offline Kubernetes render/release checks. Keep cloud credentials out of CI jobs.
3. **Prepare one release bundle.** Resolve a reviewed release lock and verified schema, verify their SHA-256 and the Vertex/RAG identifiers, then build and push the four app images. Record `Git SHA -> four registry digests -> schema hash -> model ID -> RAG manifest generation/snapshot digest` in a machine-readable manifest. Pass that manifest and schema through a retained, immutable workflow artifact or an access-controlled versioned object. The deploy job must consume the same bundle; it must not rebuild images or recalculate pins.
4. **Gate the public deployment.** Use a protected GitHub `production` environment with required reviewer approval for the initial rollout. Use job-level concurrency with cancellation disabled so releases cannot overlap. Before touching Kubernetes, check that the named cluster exists, the target context and project match, the certificate is `ACTIVE`, and the release inputs match the checked-in base ConfigMap. If the cluster is absent, fail with a clear “operator must recreate it” result. Do not invoke `create-gke.sh` from CD.
5. **Deploy and verify.** Authenticate the deployment job to Google with GitHub OIDC federation, obtain credentials for only `landmarkers` in `us-central1-a`, generate the digest-pinned Kustomize overlay from the release bundle, and run an adapted `deploy-gke.sh`. Wait for all four Deployments and the Gateway. Check the public HTTPS route, static assets, and health/readiness; run a bounded live proposal/chat smoke test only after the route is ready, with request and response content excluded from logs. Record the result in the workflow summary.
6. **Publish evidence and support rollback.** Keep the previous release manifest and current four digests before changing workloads. On failure, report which stage failed and the manual rollback command. A later iteration may automate rollback after proving the previous release bundle is available and compatible with the schema/ConfigMap. Re-run readiness and HTTPS checks after any rollback.

The build can initially publish all four images, which matches the existing script and avoids incorrect change detection across shared files. After deployments are reliable, add Cheese-style content hashes per build context and a documented dependency map so unchanged services keep their digest and pods stay put. In either design, the bundle must list all four digests.

## Setup required before the first deployment run

1. **Choose the source of truth for release pins.** Put a sanitized, reviewed release lock in Git, or store a versioned lock in a protected GCS location; no credentials belong in it. Make the verified schema retrievable by immutable object generation or a reviewed repository artifact. Update `check-release.py` and the deployment scripts to accept explicit paths and verify the schema hash and RAG manifest/snapshot identity. The example lock is a template, not a deployable release.
2. **Create a GitHub deploy identity.** Configure an OIDC trust restricted to this repository, `main`, and the protected production environment. Grant the deploy identity only the registry publish, cluster credential/Kubernetes deployment, and read permissions it needs. Keep pod workload identities separate; do not add a Google JSON key to Actions. Validate the exact Google IAM and Kubernetes RBAC permissions during implementation.
3. **Configure GitHub.** Add project/region/zone and cluster/registry identifiers as variables, the federation provider and deploy-service-account identifiers, branch protection requiring CI, and the `production` environment reviewers. Keep the deployment job on `main`; reject stale manual requests when `main` has moved unless the selected SHA is deliberately approved.
4. **Set a cluster lifecycle rule.** The cluster is currently offline. An operator must first confirm the certificate, cost window, Cloudflare DNS-only `_acme-challenge` record, intended public A record, and approved spend, then run the existing create/identity/deploy sequence. The CD workflow should only update an existing cluster. The shutdown command remains `deployment/scripts/undeploy-gke.sh --delete-cluster` for removing cluster and reserved IP.
5. **Prepare a recovery record.** Retain prior release manifests/digests long enough for rollback, document the restore procedure, and ensure registry retention does not delete referenced images. A pod restart discards Research Desk's in-memory results; RAG restores its pinned GCS snapshot. Treat those as expected rollout effects and verify the restored index identity.

## Implementation sequence and acceptance gates

| Phase | Proposed changes | Gate before next phase |
| --- | --- | --- |
| A. Reproducible release inputs | Add reviewed lock/schema delivery and release-bundle format; refactor scripts to accept explicit paths and check hashes. | A clean checkout can render all four digest-pinned workloads from a test bundle without local ignored files or cloud access. A tampered schema or changed RAG pin fails. |
| B. CI | Make the current CI reusable and read-only; include Research Desk build and offline Kubernetes validation. | CI passes on `main` at the exact SHA to be deployed; a formatting issue fails rather than producing a new commit mid-run. |
| C. Identity and publish | Set up restricted federation and a deploy workflow that publishes four images once and saves a release bundle. | The run records four valid registry digests and uses no long-lived credential file. No cluster mutation occurs yet. |
| D. Controlled GKE deploy | Add the protected deploy job, existing-cluster/certificate preflight, serialized rollout, and HTTPS smoke checks. | A manual run deploys an approved SHA to the recreated cluster; absent cluster and bad certificate fail before rollout. |
| E. Rollback and opt-in automation | Rehearse rollback using retained digests; then enable `/deploy-app` on `main` if desired. | A failed deployment can restore the prior four-digest release; an ordinary push or PR cannot open the public service. |

The likely code touch points are `.github/workflows/ci.yaml`, a new deploy workflow, `deployment/scripts/push-gke-images.sh`, `deployment/scripts/deploy-gke.sh`, `deployment/scripts/check-release.py`, and a small release-bundle generator/validator. Keep `create-gke.sh`, `setup-gke-identity.sh`, Cloudflare DNS, and model/RAG publication under separate operator or ML workflows.

## Open decisions for implementation

- Where should the verified schema and canonical release lock live: reviewed Git files or immutable GCS generations? The choice must preserve the existing hash and model/RAG pins and work on a clean runner.
- After the first manual rollout, should `/deploy-app` on `main` trigger a production deployment automatically, or should production remain manual with environment approval?
- How long should release bundles and image digests be retained for rollback, and who owns the manual cluster recreation/shutdown window?

No deployment should be enabled until phases A–C and the production environment protections are complete.
