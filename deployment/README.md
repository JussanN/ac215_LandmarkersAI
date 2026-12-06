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

Stage 4 ran in the single zonal Standard cluster `landmarkers` in project `apcomp-215-508000`, zone `us-central1-a`, context `gke_apcomp-215-508000_us-central1-a_landmarkers`, namespace `landmarkers`. It used two fixed `e2-standard-2` nodes, the existing Artifact Registry repository and bucket, Workload Identity Federation, and one global external Gateway. Only Research Desk was routed publicly; all four Kubernetes Services were ClusterIP. **The public deployment was taken down on December 2, 2026 ET. The former URL `http://34.49.52.74/` is offline.** The next deployment is prepared for `https://landmarkersai.com/` and requires its DNS records before use.

Requirements: `gcloud`, `gke-gcloud-auth-plugin`, `kubectl`, Docker, `uv`, and access to the selected project. The credential-free lock, lock SHA-256, and classifier schema are reviewed in `deployment/releases/production/`. `check-release.py` verifies the hashes and selected Vertex/RAG pins before cloud commands. Update the lock and its SHA-256 when a serving selection changes. The target and serving pins are injected into rendered manifests from this reviewed lock; source manifests contain placeholders. The scripts read project, zone, cluster, namespace, address, registry, certificate, and hostname from the same lock.

The domain is registered with Cloudflare. In Cloudflare DNS, add a **DNS-only CNAME** with Name `_acme-challenge` and Target `5e16a64f-983f-47b6-bfea-1aa28aeaf03b.10.authorize.certificatemanager.goog`. Keep this record so Google can renew the certificate. The Google-managed certificate `landmarkersai-com` and certificate map `landmarkersai-com-map` are already created in the project. Wait for the certificate to report `ACTIVE` before creating the cluster:

```bash
gcloud certificate-manager certificates describe landmarkersai-com --location=global --project=apcomp-215-508000 --format='value(managed.state)'
```

The cluster remains offline until explicitly recreated. After the certificate is active, the redeploy sequence is:

```bash
bash deployment/scripts/push-gke-images.sh     # build, push, pin four immutable digests
bash deployment/scripts/setup-gke-base.sh       # one-time base setup; preserves existing named address
bash deployment/scripts/setup-gke-node-access.sh # one-time node registry IAM bootstrap
bash deployment/scripts/setup-gke-identity.sh    # one-time workload IAM bootstrap
bash deployment/scripts/create-gke.sh            # disposable cluster; requires named address
bash deployment/scripts/reopen-gke.sh --confirm-reopen landmarkersai.com  # manually restore public site
ip=$(gcloud compute addresses describe landmarkers-gke-ip --global --project apcomp-215-508000 --format='value(address)')
echo "Add a DNS-only Cloudflare A record: @ -> $ip"
# Pause here: add the A record in Cloudflare and wait for DNS to resolve to $ip.
uv run --project deployment --locked python deployment/scripts/verify-gke.py https://landmarkersai.com
bash deployment/scripts/scale-gke.sh           # 1 -> 2 -> 1 resolver demonstration
```

To take the app offline while keeping the cluster for a later deploy, run `bash deployment/scripts/undeploy-gke.sh`. It removes the HTTPRoute and Gateway first, waits for the public forwarding rule to disappear, and then deletes the dedicated `landmarkers` namespace and its workloads. The cluster and reserved IP continue to incur charges. For cost-saving shutdown, run `bash deployment/scripts/undeploy-gke.sh --delete-cluster`. This removes the Gateway, namespace, and cluster while retaining the named global address. Cloudflare DNS stays unchanged and the next cluster reuses that address. The unused reserved IP may still incur charges. Both forms are safe to rerun when the cluster is absent. The script targets the fixed project, zone, and context above; it does not delete the existing registry, images, or bucket.

For an update while the site is already online, run `bash deployment/scripts/deploy-gke.sh`. It requires the existing cluster, active namespace, Gateway, and HTTPRoute, and applies only workload resources and the classifier schema. It cannot create the public entry point. After an intentional undeploy, the normal command exits before applying anything. An operator must first run `bash deployment/scripts/reopen-gke.sh --confirm-reopen landmarkersai.com` in the existing cluster; cluster creation remains a separate bootstrap action. The reopen command applies the namespace and public Gateway/route and waits for them to become ready. Neither command is invoked by PR or push workflows.

`push-gke-images.sh` writes a complete ignored bundle at `var/kubernetes/release-bundle.json` only after all four image digests are available. It records the source SHA, reviewed lock/schema hashes, serving pins, and four immutable image references. `release-bundle.py render` derives the ignored `deployment/k8s/gke-generated/` overlay and `var/kubernetes/gke-image-digests.txt` from the bundle. Both deployment commands validate the bundle and rendered manifest before their first cloud call. A clean checkout retrieves the lock and schema from Git; the future publish job must supply four digests and retain the bundle as a release artifact. To reuse a local digest list after a new commit, run `uv run --project deployment --locked python deployment/scripts/release-bundle.py create --digest-list var/kubernetes/gke-image-digests.txt`, then use the normal update or explicit reopen command as appropriate. For a full release rollback, restore the prior bundle and set `LANDMARKERS_RELEASE_BUNDLE` to its path; it must match the checked-out source SHA and reviewed inputs. For a single Deployment, `kubectl --context gke_apcomp-215-508000_us-central1-a_landmarkers -n landmarkers rollout undo deployment/<service>` remains available.

Known limitations: the app has no end-user login or rate limit; Desk stores results and chat in one pod and loses them on restart; RAG restores its pinned GCS snapshot on pod start and has no persistent volume. The resolver needs NYC GeoSearch network access. The cluster is zonal with two fixed nodes, not a highly available regional deployment. Gemini, Vertex, traffic, and image storage charges are additional to the fixed cluster estimate; monitor the approved $220/month infrastructure ceiling.

## Pinned deployment CLI and GitHub OIDC

`deployment/toolchain.Dockerfile` pins the Google Cloud CLI and Docker CLI images plus `uv`. Build it with `docker build -f deployment/toolchain.Dockerfile -t landmarkers-deployment-toolchain:593.0.0 .`, then run `bash deployment/scripts/in-toolchain.sh deployment/scripts/deploy-gke.sh` for an already-open site. The same wrapper accepts `push-gke-images.sh` and the operator scripts. The wrapper mounts the checkout, Docker socket, and kubeconfig. Docker must be running. The Dockerfile has not been built in this checkout because the local Docker daemon is unavailable.

For GitHub Actions, use `google-github-actions/auth` with `workload_identity_provider`, `service_account`, `create_credentials_file: true`, and `export_environment_variables: true` after checkout, with `id-token: write`. Run `in-toolchain.sh` in a later step of the same job. The wrapper maps the generated `external_account` credential configuration from the workspace into `/workspace`, exports both `GOOGLE_APPLICATION_CREDENTIALS` and `CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE`, and forwards GitHub's OIDC token request variables. No service-account private key is needed. Dispatch the read-only `deployment-toolchain-oidc.yaml` workflow after configuring `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_DEPLOY_SERVICE_ACCOUNT` repository variables. It checks the config type, token exchange, and project read access inside the image without printing a token; a live run has not yet been performed. [Google's CLI docs](https://docs.cloud.google.com/sdk/docs/authenticate) and [the GitHub auth action](https://github.com/google-github-actions/auth) document this configuration.
