# Local Kubernetes rehearsal

This package runs the four existing application images in one kind cluster. Research Desk is the only externally reachable Service, at `http://127.0.0.1:18110/`. The three backends use ClusterIP Services. RAG restores its pinned GCS snapshot into pod-local storage on every start; Desk keeps results and chat turns in one process.

Requirements: Docker, `kind`, `kubectl`, Python 3 with PyYAML, and a readable local Google Application Default Credentials file with access to the pinned snapshot and live provider resources. The deployment script puts the ADC file in a Secret **only in the local kind cluster**. The file and Secret are not committed or included in an image. `LANDMARKERS_ADC_FILE` can select a nondefault ADC path.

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

Stage 4 ran in the single zonal Standard cluster `landmarkers` in project `apcomp-215-508000`, zone `us-central1-a`, context `gke_apcomp-215-508000_us-central1-a_landmarkers`, namespace `landmarkers`. It used two fixed `e2-standard-2` nodes, the existing Artifact Registry repository and bucket, Workload Identity Federation, and one global external HTTP Gateway. Only Research Desk was routed publicly; all four Kubernetes Services were ClusterIP. **The public deployment was taken down on December 2, 2026 ET. The former URL `http://34.49.52.74/` is offline and may change on redeploy.**

Requirements: `gcloud`, `gke-gcloud-auth-plugin`, `kubectl`, Docker, Python 3 with PyYAML, and access to the selected project. Confirm the selected release lock and schema before a redeploy. The scripts use fixed project, zone, cluster, namespace, and address names to prevent accidental deployment to another environment.

```bash
bash deployment/scripts/create-gke.sh          # existing cluster/address are reused
bash deployment/scripts/setup-gke-identity.sh  # Desk/RAG/orchestrator IAM; no resolver cloud grant
bash deployment/scripts/push-gke-images.sh     # build, push, pin four immutable digests
bash deployment/scripts/deploy-gke.sh          # apply schema, Kustomize, and wait for readiness
ip=$(gcloud compute addresses describe landmarkers-gke-ip --global --project apcomp-215-508000 --format='value(address)')
python3 deployment/scripts/verify-gke.py "http://$ip"
bash deployment/scripts/scale-gke.sh           # 1 -> 2 -> 1 resolver demonstration
```

The generated digest overlay is ignored at `deployment/k8s/gke-generated/`; the digest list is in ignored `var/kubernetes/gke-image-digests.txt` and copied to the Stage 4 status record. Rerunning `push-gke-images.sh` creates a new image set. On the original workstation, the ignored generated overlay can be reused to redeploy the same digests without rebuilding; on another workstation, run the push script first. To roll back a Deployment with a prior revision, run `kubectl --context gke_apcomp-215-508000_us-central1-a_landmarkers -n landmarkers rollout undo deployment/<service>`; for a full release rollback, restore the prior four digests in the generated overlay and rerun `deploy-gke.sh`. Keep the verified schema and RAG release lock aligned with the selected images. To stop cluster costs after the showcase, delete the GKE cluster and global address with `gcloud` after preserving evidence; the scripts do not delete them automatically.

Known limitations: the public URL is HTTP without a DNS name or TLS; Desk stores results and chat in one pod and loses them on restart; RAG restores its pinned GCS snapshot on pod start and has no persistent volume. The resolver needs NYC GeoSearch network access. The cluster is zonal with two fixed nodes, not a highly available regional deployment. Gemini, Vertex, traffic, and image storage charges are additional to the fixed cluster estimate; monitor the approved $220/month infrastructure ceiling.
