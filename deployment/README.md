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

`deploy-kind.sh` checks `var/kubernetes/release-lock.yaml` and the verified local schema against the base ConfigMap before building. It tags each image from its built content, loads the images into kind, creates the local schema ConfigMap, and waits for all four Deployments. The generated image overlay and verification state are ignored by Git. `verify-kind.sh` checks public page/API and private resolver/RAG routes, replaces RAG and Desk pods, and checks their documented restore/result behavior. It sends one live proposal and chat request for each Desk incarnation; the console output contains IDs and statuses rather than proposal text.

The optional `browser-kind.py` uses installed Chrome and the Python `websocket-client` package to submit the prefilled proposal through the actual form. It saves a screenshot under ignored `var/kubernetes/` after the result and chat action render.

If Vertex or Gemini is unavailable during local testing, run `KIND_OFFLINE=1 deployment/scripts/deploy-kind.sh` and then `deployment/scripts/verify-kind.sh`. That overlay uses the bundled Desk demo fixture for the browser path. RAG still performs a real GCS restore, and the resolver still calls NYC GeoSearch. Record this evidence as offline; repeat the live proposal and chat at Stage 4 through the GKE public URL.

The schema ConfigMap and ADC Secret are created outside the checked-in Kustomize package. Do not apply the kind overlay to GKE.

## Public GKE deployment

Stage 4 ran in the single zonal Standard cluster `landmarkers` in project `apcomp-215-508000`, zone `us-central1-a`, context `gke_apcomp-215-508000_us-central1-a_landmarkers`, namespace `landmarkers`. It used two fixed `e2-standard-2` nodes, the existing Artifact Registry repository and bucket, Workload Identity Federation, and one global external Gateway. Only Research Desk was routed publicly; all four Kubernetes Services were ClusterIP. **The public deployment was taken down on December 2, 2026 ET. The former URL `http://34.49.52.74/` is offline.** The next deployment is prepared for `https://landmarkersai.com/` and requires its DNS records before use.

Requirements: `gcloud`, `gke-gcloud-auth-plugin`, `kubectl`, Docker, `uv`, and access to the selected project. Confirm the selected release lock and schema before a redeploy. The scripts use fixed project, zone, cluster, namespace, and address names to prevent accidental deployment to another environment.

The domain is registered with Cloudflare. In Cloudflare DNS, add a **DNS-only CNAME** with Name `_acme-challenge` and Target `5e16a64f-983f-47b6-bfea-1aa28aeaf03b.10.authorize.certificatemanager.goog`. Keep this record so Google can renew the certificate. The Google-managed certificate `landmarkersai-com` and certificate map `landmarkersai-com-map` are already created in the project. Wait for the certificate to report `ACTIVE` before creating the cluster:

```bash
gcloud certificate-manager certificates describe landmarkersai-com --location=global --project=apcomp-215-508000 --format='value(managed.state)'
```

The cluster remains offline until explicitly recreated. After the certificate is active, the redeploy sequence is:

```bash
bash deployment/scripts/push-gke-images.sh     # build, push, pin four immutable digests
bash deployment/scripts/create-gke.sh          # existing cluster/address are reused
bash deployment/scripts/setup-gke-identity.sh  # Desk/RAG/orchestrator IAM; no resolver cloud grant
bash deployment/scripts/deploy-gke.sh          # apply schema, Kustomize, and wait for readiness
ip=$(gcloud compute addresses describe landmarkers-gke-ip --global --project apcomp-215-508000 --format='value(address)')
echo "Add a DNS-only Cloudflare A record: @ -> $ip"
# Pause here: add the A record in Cloudflare and wait for DNS to resolve to $ip.
uv run --project deployment --locked python deployment/scripts/verify-gke.py https://landmarkersai.com
bash deployment/scripts/scale-gke.sh           # 1 -> 2 -> 1 resolver demonstration
```

To take the app offline while keeping the cluster for a later deploy, run `bash deployment/scripts/undeploy-gke.sh`. It removes the HTTPRoute and Gateway first, waits for the public forwarding rule to disappear, and then deletes the dedicated `landmarkers` namespace and its workloads. The cluster and reserved IP continue to incur charges. To remove those as well, run `bash deployment/scripts/undeploy-gke.sh --delete-cluster`. Both forms are safe to rerun when the cluster is absent. The script targets the fixed project, zone, and context above; it does not delete the existing registry, images, or bucket.

The generated digest overlay is ignored at `deployment/k8s/gke-generated/`; the digest list is in ignored `var/kubernetes/gke-image-digests.txt` and copied to the Stage 4 status record. Run `push-gke-images.sh` before the first HTTPS redeploy so the Desk image includes the secure-cookie setting. A later normal redeploy can reuse the generated digests without rebuilding. To roll back a Deployment with a prior revision, run `kubectl --context gke_apcomp-215-508000_us-central1-a_landmarkers -n landmarkers rollout undo deployment/<service>`; for a full release rollback, restore the prior four digests in the generated overlay and rerun `deploy-gke.sh`. Keep the verified schema and RAG release lock aligned with the selected images.

Known limitations: the app has no end-user login or rate limit; Desk stores results and chat in one pod and loses them on restart; RAG restores its pinned GCS snapshot on pod start and has no persistent volume. The resolver needs NYC GeoSearch network access. The cluster is zonal with two fixed nodes, not a highly available regional deployment. Gemini, Vertex, traffic, and image storage charges are additional to the fixed cluster estimate; monitor the approved $220/month infrastructure ceiling.
