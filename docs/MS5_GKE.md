# Deploy the live Research Desk to GKE

Run the commands from the repository root in WSL, Linux or Cloud Shell. The MS4 Compose stack remains available for local work. The MS5 release runs the same proposal and chat interface and adds a fifth, private classifier. Google Cloud bills for the cluster, load balancer, storage and model requests.

## One-time team setup

One person with access to the team GCP project, buckets and GitHub repository runs this section. Use current Google Cloud CLI, the GKE auth plugin, kubectl, GitHub CLI, Bash 4+ and Python 3. Run `gcloud auth login` and `gh auth login` for your own accounts if needed. The operator needs permissions to enable APIs, create service accounts and IAM bindings, attach the node service account, create the cluster, configure Kubernetes RBAC and set GitHub Actions variables. Check project billing, regional GKE quotas and access to Gemini for the team project. Bootstrap uses a dedicated regional Autopilot cluster, immutable-tag Artifact Registry and the existing data bucket.

```bash
export GCP_PROJECT=apcomp-215-508000
export GCP_REGION=us-central1
export GKE_LOCATION=us-central1
export GKE_CLUSTER=landmarkers-ms5
export GAR_REPOSITORY=landmarkers-ms5
export GITHUB_REPOSITORY="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"
export PREPARED_DATA_URI=gs://landmarkersai/datasets/prepared
export MODEL_RELEASE_ROOT=gs://landmarkersai/ms5/releases

# Check the selected target and that the two existing model inputs are readable.
printf '%s\n' "$GITHUB_REPOSITORY" "$GCP_PROJECT"
gcloud storage ls "$PREPARED_DATA_URI/lpc_permits.csv" "$PREPARED_DATA_URI/lpc_buildings.csv"
gcloud storage ls 'gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json#1794127841762576'
bash deploy/ms5/bootstrap.sh
gh variable list --repo "$GITHUB_REPOSITORY"
```

In a fresh ZIP checkout, set `GITHUB_REPOSITORY` explicitly to the team's `owner/repository`. A Git remote lets the `gh repo view` command determine it automatically. Scheduled releases and GitHub repository dispatches run from the default branch, so the workflow expects the team repository to use `main` as its default. Bootstrap can be rerun after resolving an IAM permission error. It sets the nine GitHub variables shown below and writes no credential files into the repository.

| Variable | Example or origin |
| --- | --- |
| `GCP_PROJECT` | `apcomp-215-508000` |
| `GCP_REGION`, `GKE_LOCATION` | `us-central1` |
| `GKE_CLUSTER`, `GAR_REPOSITORY` | `landmarkers-ms5` |
| `PREPARED_DATA_URI`, `MODEL_RELEASE_ROOT` | The two bucket paths above |
| `GCP_WIF_PROVIDER` | Full resource name returned by Google |
| `GCP_DEPLOY_SA` | `ms5-deploy@PROJECT.iam.gserviceaccount.com` |

The GKE node identity pulls images. The GitHub deploy identity can read training inputs, create model objects under the MS5 release prefix, publish app images and deploy into the `landmarkers-ms5` namespace. The cluster uses a DNS management endpoint for GitHub-hosted runners. The GitHub trust condition matches your numeric repository and owner IDs and the `main` ref. Keep that branch protected. The app uses Workload Identity to read its data and use Vertex Gemini. The property resolver only needs the public NYC GeoSearch service. For configuration details, see [Google's GKE Workload Identity guide](https://cloud.google.com/kubernetes-engine/docs/how-to/workload-identity) and [GitHub federation setup](https://cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines).

The release bucket must use uniform bucket-level access for the prefix-scoped write grant. If the shared bucket uses legacy object ACLs, create a dedicated release bucket before running bootstrap.

```bash
export MODEL_RELEASE_BUCKET="${GCP_PROJECT}-landmarkers-ms5-releases"
gcloud storage buckets create "gs://$MODEL_RELEASE_BUCKET" --project="$GCP_PROJECT" \
    --location="$GCP_REGION" --uniform-bucket-level-access
export MODEL_RELEASE_ROOT="gs://$MODEL_RELEASE_BUCKET/ms5/releases"
```

If the team uses a different RAG bucket, set `RAG_BUCKET` before bootstrap and grant runtime read access to the snapshot bucket referenced by the manifest if it differs. On an existing regional cluster, enable Workload Identity, DNS control-plane access and grant Artifact Registry Reader to its actual node identity. Ensure the nodes have outbound network access to Google APIs, Chroma's MiniLM download and NYC GeoSearch. Private nodes may need a Cloud NAT gateway or an approved egress route.

## Choose the live configuration

The defaults match the uploaded MS4 Compose deployment. The RAG pod restores manifest generation `1794127841762576` and verifies its archive before serving. The MS4 handoff records 21,127 chunks. At cold start the pod warms Chroma's 384-dimensional MiniLM encoder. Gemini generates reports and answers. Confirm that the configured Gemini IDs are currently available in the team's project and location. The Research Council needs at least two distinct supported IDs.

To change settings, create a JSON object and set one optional GitHub variable. This example selects the global Gemini location.

```bash
gh variable set LIVE_CONFIG_JSON --repo "$GITHUB_REPOSITORY" \
  --body '{"GCP_LOCATION":"global","DESK_LOCATION":"global"}'
```

Other keys include `GENERATIVE_MODEL`, `DESK_ANALYST_MODEL`, `DESK_REVIEWER_MODEL`, `DESK_CRITIC_MODEL`, `DESK_CHAIR_MODEL`, and `DESK_CHAIR_THINKING_LEVEL` (empty or `HIGH` on a supported chair). Change `RAG_MANIFEST_URI` and `RAG_MANIFEST_GENERATION` together when approving another index. The release takes the orchestrator's prepared-building path and exact GCS object generation from the same model-source record used to train the classifier. Keep those generations available for active releases and rollbacks.

## Deploy, verify and capture evidence

Open a pull request containing the bundle, review the tests and merge to `main` after the one-time setup. The GitHub release job publishes a validated model, builds five tagged images, authenticates to GKE and runs `bash deploy/ms5/rollout.sh`. Pull requests can run their tests without production credentials. The classifier loads the new version from the gate-approved GCS URI. No pre-existing Vertex classification endpoint or host-mounted ADC file is needed.

| Service | Route and role | Access |
| --- | --- | --- |
| research-desk | `/`, `/api/config`, `/api/analyze` and chat | Public Service on port 80 forwards to 18100 |
| orchestrator | `/analyze`, port 8080 | Cluster only |
| property-resolver | `/resolve`, port 8000 | Cluster only |
| rag-service | `/health`, `/retrieve`, `/query`, port 8001 | Cluster only |
| classifier | `/health`, `/predict`, port 8080 | Cluster only |

The rollout first validates manifests on the API server. It waits for pod readiness, obtains the load-balancer URL, then runs a real proposal and chat check with `EXPECTED_MODEL_VERSION` set. This uses the team's Gemini quota. A failed update attempts to restore the prior Deployment revisions. On a failed first install it scales new app pods to zero pending repair. GitHub logs and `var/ms5/evidence/rollout.log` record what happened. Service routing is public HTTP for the course demo. Use public example addresses. A custom domain, TLS and visitor authentication would be additional deployment work for a commercial release.

After the GitHub release succeeds, record the scaling demonstration from an authenticated terminal.

```bash
gcloud container clusters get-credentials "$GKE_CLUSTER" --region="$GKE_LOCATION" \
    --project="$GCP_PROJECT" --dns-endpoint
kubectl -n landmarkers-ms5 get deploy,svc,pods -o wide
export APP_URL="$(bash deploy/ms5/public-url.sh)"
curl -fsS "$APP_URL/api/config"
bash deploy/ms5/scale-evidence.sh
ls -lt var/ms5/evidence/scaling-*.log
```

Open `APP_URL` on a phone using mobile data. Submit **420 West 45th Street, New York, NY** with **Repair the existing front entrance door in kind**. Verify a scored pathway, rule and permit evidence, and a generated report. Run the linked chat after the analysis and test Council if you plan to present it. For the printed handout, see [Generate the booth QR](MS5_SHOWCASE.md#generate-the-booth-qr).

The scale script records the original replica count, scales the stateless resolver up by one, waits for readiness, then restores the original count. Run it outside a release window. Save a screenshot or include the timestamped real log with your submission. Research Desk holds its signing key and analysis history in one process, so the deployment uses one worker and one replica. A redeploy or restart invalidates old analysis links. Start a fresh analysis after a rollout.

## Reproduce a release manually

Use the model gate, exact source record and image tag from a successful or interrupted Actions release. The runner publishes its inputs as an artifact. Put the actual training input record at `var/ms5/model-source.json`, or set `MODEL_SOURCE_FILE` to its location. The following commands prompt for the two release-specific values.

```bash
read -rp 'Existing image tag from Actions: ' IMAGE_TAG
read -rp 'Approved model URI ending in /model: ' MODEL_URI
export IMAGE_TAG MODEL_URI
export IMAGE_PREFIX="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/${GAR_REPOSITORY}"
python3 deploy/ms5/render.py > /tmp/landmarkers-ms5-k8s.json
kubectl apply --dry-run=server -f /tmp/landmarkers-ms5-k8s.json
bash deploy/ms5/rollout.sh
```

Before GCP setup you can inspect the shape of the deployment locally. This command produces a preview with example image and model identities. Never apply that preview to a cluster.

```bash
GCP_PROJECT=example-project IMAGE_PREFIX=us-central1-docker.pkg.dev/example-project/ms5 \
  IMAGE_TAG=preview-1 MODEL_URI=gs://example-bucket/releases/preview-1/model \
  python3 deploy/ms5/render.py > /tmp/landmarkers-ms5-preview.json
```

## Diagnose a failed run

```bash
kubectl -n landmarkers-ms5 get events --sort-by=.lastTimestamp | tail -30
kubectl -n landmarkers-ms5 describe deployment rag-service
kubectl -n landmarkers-ms5 logs deployment/rag-service --tail=100
kubectl -n landmarkers-ms5 logs deployment/classifier --tail=100
kubectl -n landmarkers-ms5 logs deployment/orchestrator --tail=100
kubectl -n landmarkers-ms5 describe service research-desk
```

An `ImagePullBackOff` usually points to a missing image tag, registry path or node read permission. A RAG startup failure can indicate blocked model downloads, a missing pinned object generation or a checksum mismatch. A classifier startup failure can indicate a missing model artifact, a gate/hash mismatch or bucket IAM. A proposal that returns a partial result can indicate provider quota, a changed address match, inaccessible building data or a missing evidence source. Inspect the component status and workload logs. The proposal check exercises the dependencies behind the health endpoints. Re-run the live acceptance check after repairing the failing dependency.

Leave the public Service running through the scheduled booth and grading window. Coordinate removal of the dedicated MS5 cluster and its load balancer with the team after review to end those charges. Retain submitted evidence, model gate records and the MS4 data bucket.
