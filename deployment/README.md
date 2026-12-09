# Local Kubernetes rehearsal

This package runs the four existing application images in one kind cluster. Research Desk is the only externally reachable Service, at `http://127.0.0.1:18110/`. The three backends use ClusterIP Services. RAG restores its pinned GCS snapshot into pod-local storage on every start; Desk keeps results and chat turns in one process.

Requirements: Docker, `kind`, `kubectl`, `uv`, and a readable local Google Application Default Credentials file with access to the pinned snapshot and live provider resources. Deployment checks run in the pinned Python environment from `deployment/pyproject.toml`; `uv` installs it on first use. The deployment script puts the ADC file in a Secret **only in the local kind cluster**. The file and Secret are not committed or included in an image. `LANDMARKERS_ADC_FILE` can select a nondefault ADC path.

```bash
deployment/scripts/create-kind.sh
deployment/scripts/deploy-kind.sh
deployment/scripts/verify-kind.sh
python3 deployment/scripts/browser-kind.py  # optional real Chrome form check on macOS
deployment/scripts/delete-kind.sh
```

`deploy-kind.sh` checks the reviewed production lock and schema in `deployment/releases/production/` against the base ConfigMap before building. It tags each image from its built content, loads the images into kind, creates the local schema ConfigMap, and waits for all four Deployments. The generated image overlay and verification state are ignored by Git. `verify-kind.sh` checks public page/API and private resolver/RAG routes, replaces RAG and Desk pods, and checks their documented restore/result behavior. It sends one live proposal and chat request for each Desk incarnation; the console output contains IDs and statuses rather than proposal text.

The optional `browser-kind.py` uses installed Chrome and the Python `websocket-client` package to submit the prefilled proposal through the actual form. It saves a screenshot under ignored `var/kubernetes/` after the result and chat action render.

If Vertex or Gemini is unavailable during local testing, run `KIND_OFFLINE=1 deployment/scripts/deploy-kind.sh` and then `deployment/scripts/verify-kind.sh`. That overlay uses the bundled Desk demo fixture for the browser path. RAG still performs a real GCS restore, and the resolver still calls NYC GeoSearch. Record this evidence as offline; repeat the live proposal and chat at Stage 4 through the GKE public URL.

The schema ConfigMap and ADC Secret are created outside the checked-in Kustomize package. Do not apply the kind overlay to GKE.

## Public GKE deployment

The production target is the zonal Standard cluster `landmarkers` in project `apcomp-215-508000`, zone `us-central1-a`, context `gke_apcomp-215-508000_us-central1-a_landmarkers`, namespace `landmarkers`. The cluster uses two fixed `e2-standard-2` nodes. The public application URL is `https://landmarkersai.com/`; only Research Desk is routed through the GKE Gateway. The former Stage 4 HTTP IP is historical and must not be used for production checks. The reserved global address `landmarkers-gke-ip`, certificate, certificate map, Artifact Registry repository, bucket, model, and RAG snapshot are long-lived resources.

Requirements: `gcloud`, `gke-gcloud-auth-plugin`, `kubectl`, `curl`, `dig`, Docker, `uv`, and access to the selected project. The credential-free lock, lock SHA-256, and classifier schema are reviewed in `deployment/releases/production/`. `check-release.py` verifies the hashes and selected Vertex/RAG pins. Update the lock and its SHA-256 when a serving selection changes. The scripts read the production project, zone, cluster, namespace, address, registry, certificate, and hostname from this lock; rendered manifests receive its serving pins.

Cloudflare owns the DNS-only `@` A record and `_acme-challenge` CNAME. Keep the A record pointed at the current value of `landmarkers-gke-ip` and the CNAME pointed at `5e16a64f-983f-47b6-bfea-1aa28aeaf03b.10.authorize.certificatemanager.goog` for certificate renewal. The application update checks both public records against the reserved address and expected ACME target. It also requires the Google-managed certificate `landmarkersai-com` to be `ACTIVE` and the certificate map `landmarkersai-com-map` to exist. The deployment scripts do not edit DNS.

### Update an already public application

Resolve all four images to immutable digests and create a complete release bundle, then apply that bundle to the existing public application:

```bash
bash deployment/scripts/push-gke-images.sh
bash deployment/scripts/deploy-gke.sh
uv run --project deployment --locked python deployment/scripts/verify-gke.py https://landmarkersai.com
```

`deploy-gke.sh` validates the bundle and rendered manifests, checks the reserved address, certificate, DNS, existing cluster, namespace, Gateway, and HTTPRoute, then applies only workload resources and the classifier schema. It waits for all four Deployments. It refuses an absent public route before applying workloads; it cannot create or reopen the public entry point.

### Take the public site offline or reopen it

```bash
bash deployment/scripts/undeploy-gke.sh
bash deployment/scripts/reopen-gke.sh --confirm-reopen landmarkersai.com
```

The default undeploy deletes the HTTPRoute and Gateway, waits for their public forwarding rule to disappear, and leaves the cluster, namespace, and workloads running. Routine reopen requires the explicit hostname confirmation; it waits for the existing workloads, restores the Gateway, route, and public policies, then waits for Gateway programming and an HTTPS 200 response. It does not need a release bundle when the namespace still exists. It does not publish images, recreate the cluster, or change DNS. The cluster and workloads continue to incur charges while the public site is offline.

If an older undeploy removed the namespace, `reopen-gke.sh` restores it and its workloads from a saved release bundle or digest list. It fails if neither is available; it never selects new image tags on its own.

### Delete or recreate the cluster

```bash
bash deployment/scripts/undeploy-gke.sh --delete-cluster
```

This removes the Gateway, namespace, and cluster while retaining `landmarkers-gke-ip`, DNS, certificate, registry, images, and bucket. An unused reserved IP may still incur charges. To restore a deleted cluster, run the bootstrap scripts, supply a valid release bundle (or run `push-gke-images.sh` to create one), then use the explicit reopen command:

```bash
bash deployment/scripts/setup-gke-base.sh
bash deployment/scripts/setup-gke-node-access.sh
bash deployment/scripts/setup-gke-identity.sh
bash deployment/scripts/create-gke.sh
bash deployment/scripts/reopen-gke.sh --confirm-reopen landmarkersai.com
```

`setup-gke-base.sh` preserves an existing named address; do not create a replacement IP or duplicate Cloudflare records. Reopening after cluster deletion restores the namespace and workloads from the release bundle.

### Release bundles and recovery

`push-gke-images.sh` tags each image from its checked-in Docker build inputs. It reuses the Artifact Registry digest when that content tag exists and builds/pushes only missing tags. Resolver changes also rebuild Orchestrator because its Dockerfile copies Resolver code; unrelated Desk or RAG edits do not rebuild Resolver. The first run after switching from timestamp tags may build all four images once. The script writes `var/kubernetes/release-bundle.json` only after all four digests are available. The bundle records the source SHA, reviewed lock and schema hashes, serving pins, and immutable image references. `release-bundle.py render` derives the ignored `deployment/k8s/gke-generated/` overlay and `var/kubernetes/gke-image-digests.txt` from it. The app update and deleted-namespace recovery validate the bundle before applying workloads. A prior bundle can be restored with `LANDMARKERS_RELEASE_BUNDLE`, provided the checkout matches that bundle's source SHA and reviewed inputs. A single Deployment can also use `kubectl --context gke_apcomp-215-508000_us-central1-a_landmarkers -n landmarkers rollout undo deployment/<service>`; this does not restore the matching schema or all four images.

Known limitations: the app has no end-user login or rate limit; Desk stores results and chat in one pod and loses them on restart; RAG restores its pinned GCS snapshot on pod start and has no persistent volume. The resolver needs NYC GeoSearch network access. The cluster is zonal with two fixed nodes, not a highly available regional deployment. Gemini, Vertex, traffic, and image storage charges are additional to the fixed cluster estimate; monitor the approved $220/month infrastructure ceiling.

## Pinned deployment CLI and GitHub OIDC

`deployment/toolchain.Dockerfile` pins the Google Cloud CLI and Docker CLI images, `kubectl`, `kind`, and `uv`; it also installs `git`, `curl`, and `dig`. Build it with `docker build -f deployment/toolchain.Dockerfile -t landmarkers-deployment-toolchain:593.0.0 .`. Run the same deployment command inside it with `bash deployment/scripts/in-toolchain.sh bash deployment/scripts/deploy-gke.sh` when the public site is already open and a matching release bundle is present. The wrapper mounts the checkout, Docker socket, and kubeconfig. Docker must be running.

For GitHub Actions, use `google-github-actions/auth` with `workload_identity_provider`, `service_account`, `create_credentials_file: true`, and `export_environment_variables: true` after checkout, with `id-token: write`. Run `in-toolchain.sh` in a later step of the same job. The wrapper maps the generated `external_account` credential configuration from the workspace into `/workspace`, exports both `GOOGLE_APPLICATION_CREDENTIALS` and `CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE`, and forwards GitHub's OIDC token request variables. It activates that credential as the container's gcloud CLI account before starting the requested command, so `gke-gcloud-auth-plugin` can obtain a token through `gcloud config config-helper`. No service-account private key is needed. The read-only `deployment-toolchain-oidc.yaml` workflow checks the config type, token exchange, CLI account, and registry read access inside the image without printing a token. It uses the `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOY_SERVICE_ACCOUNT` repository variables. [Google's CLI docs](https://docs.cloud.google.com/sdk/docs/authenticate) and [the GitHub auth action](https://github.com/google-github-actions/auth) document this configuration.

Run `bash deployment/scripts/setup-github-oidc.sh` once as a project and GKE administrator to create or verify the dedicated GitHub pool, provider, deploy service account, registry grant, read-only project grants, and namespace-scoped Kubernetes RBAC. This bootstrap is separate from app CD. The script prints the exact nonsecret values for GitHub Actions repository variables `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOY_SERVICE_ACCOUNT`. It restricts trust to `JussanN/ac215_LandmarkersAI` on `main` and the OIDC smoke or deploy workflow. After setting the variables and merging these files to `main`, dispatch the smoke workflow there. The deploy service account has no user-managed JSON key.

### GitHub app release

Every push to `main` runs **Deploy app** through App CI, image publication, and GKE deployment. You can also use **Actions → Deploy app → Run workflow** from `main`. The workflow confirms its verified SHA is still the current `main` commit and uses GitHub OIDC to run `push-gke-images.sh` in the pinned toolchain. The publisher builds only services without matching content tags and records all four digests. It uploads `release-bundle-<source SHA>` with `var/kubernetes/release-bundle.json` and keeps it for 90 days. A rollback also needs the matching source checkout and reviewed release inputs.

For a publish-only manual run, turn `deploy_to_production` off. The publish job writes images to Artifact Registry, and the deploy job is skipped. Download the artifact from that workflow run and review its four digest-pinned images and model, RAG, and schema selection before using it for a later deployment or rollback. A publish-only run does not apply Kubernetes resources or reopen a closed site.

### GitHub deployment

The deploy job runs directly after successful CI and publishing; no GitHub environment or reviewer is required. It downloads that run's exact artifact, validates it, and calls `deploy-gke.sh` to update the existing app. That script checks the reviewed bundle, current address IP, certificate, certificate map, DNS, cluster, namespace, Gateway, and HTTPRoute before the first Kubernetes apply. A missing public route causes the job to fail without reopening it. The final `verify-gke.py` call checks the four deployed image digests and private/public HTTPS behavior, and the job summary records the SHA, pins, digests, and result. If the site is closed, an operator must reopen it separately with `reopen-gke.sh --confirm-reopen landmarkersai.com` before deploying.
