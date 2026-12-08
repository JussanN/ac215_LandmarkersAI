# Kubernetes execution status

## Stage 1 — baseline and release lock (2026-12-01)

**Status: complete for the one-cluster execution plan.** The selected Vertex/RAG artifacts and a live Desk proposal/chat baseline were verified in the earlier checks below. On December 1, the Stage 1 documents were reconciled with one cluster, four workloads, embedded Chroma, ephemeral RAG storage, and process-local Desk results. Provisional pod requests and limits are recorded in `sizing.md`. Stage 2 completion is recorded below; cluster cost and cloud-resource confirmation remain Stage 4 prerequisites.

### Changed files

- `docs/kubernetes/current-architecture.md`
- `docs/kubernetes/release-lock.example.yaml`
- `docs/kubernetes/sizing.md`
- `docs/kubernetes/cloud-environments.md`
- `docs/kubernetes/STAGE_STATUS.md`
- `docs/landmarkersai-kubernetes-execution-plan.md` (execution plan)
- `docs/kubernetes/release-lock.example.yaml` (remove obsolete shared Desk state fields)
- Ignored `var/kubernetes/release-lock.yaml` working copy; refreshed ignored `var/milestone4/420-verified-schema.json`

### Checks and evidence

| Command / evidence | Result | Type / duration |
| --- | --- | --- |
| `python3 scripts/ms4-desk/classifier_schema.py --refresh` | Pass; endpoint traffic remained 100% on deployment `777032014174879744`, model `4633984663994499072@1`; schema SHA-256 `b3fe90343ba091f52ad73e4e065cf08ed3f5acff840967f757f818f6f10bf1c5` | Live read-only Vertex/GCS metadata; about 35 s; no prediction |
| `gcloud storage objects describe` and generation-pinned `gcloud storage cat` for selected manifest | Pass; generation `1794127841762576`, 21,127 records, Chroma 1.5.9, MiniLM L6 v2 | Live GCS read; about 20 s |
| `gcloud storage objects describe` for selected snapshot | Pass; generation `1794127841479918`, 60,428,230 bytes; manifest records SHA-256 `592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56` | Live GCS metadata; about 10 s; archive bytes not rehashed locally |
| `gcloud asset search-all-resources` for relevant resource types | Existing registry, bucket, default VPC/subnet and service accounts found; no matching cluster/address/zone/certificate/router found in search | Live inventory; about 20 s; service-specific confirmation still needed |
| `gcloud billing projects describe apcomp-215-508000` | Billing enabled | Live metadata; about 1 s; budget approval unknown |
| Research Desk: `uv run --project services/research_desk --locked --extra live --with pytest python -m pytest services/research_desk/tests -q` | 54 passed, 1 warning | Fixture/mocked tests; 4.85 s test time |
| Resolver: `uv run --project services/property_resolver --locked --with pytest python -m pytest tests/property_resolver/unit tests/property_resolver/integration -q` | 21 passed, 1 warning | Fixture/mocked tests; 0.52 s test time |
| Orchestrator: `uv run --project services/orchestrator --locked --with pytest python -m pytest tests/orchestrator/unit tests/orchestrator/integration -q` | 8 passed, 1 warning | Fixture/mocked tests; 2.96 s test time |
| RAG: `uv run --project services/rag_service --locked --with pytest python -m pytest tests/rag_service/unit tests/rag_service/integration -q` | Could not install pinned `onnxruntime==1.30.0`: no macOS x86_64 wheel | Native run unavailable |
| RAG: `docker run --rm -v /Users/meghanz/ac215_LandmarkersAI:/repo:ro -w /repo -e PYTHONPATH=/repo:/app/rag_service --entrypoint /bin/sh landmarkers-ms4-rag_service:latest -c 'uv run --no-sync python -m pytest tests/rag_service/unit tests/rag_service/integration -q'` | 84 passed, 1 warning | Linux container, fixture/mocked tests; 1.45 s test time |
| `bash scripts/m4-compose.sh up -d` | Four images built and four services healthy | Local Compose with live GCS restore; no proposal during startup; roughly 3 minutes including image build |
| `bash scripts/m4-compose.sh check` | Pass: Desk/resolver/orchestrator healthy; RAG build `rag-20261101-174719-62c46847`, 21,127 records; retrieval returned 2 rule and 2 permit matches | Live local stack, GCS restored index; no Gemini/Vertex inference during this check |
| Live Desk 17 King Street HTTP workflow through `http://127.0.0.1:18100` | `/api/config` 200 live; `/api/analyze` 200, prediction available, retrieval available, report generated, warnings `[]`; saved result 200 with same ID; quick `/api/chat` 200 with answer | Live Vertex/Gemini and local Chroma; 19.15 s proposal, <0.01 s saved result, 2.51 s chat |
| `docker image ls` and local `du -sh` | Image and local disk sizes recorded in `sizing.md` | Local measurements; no CPU/memory/cold-start measurement |
| `docker stats --no-stream` | Desk 100.7 MiB, orchestrator 234 MiB, RAG 228.9 MiB, resolver 73.35 MiB | One post-request near-idle sample; not a peak |
| `bash scripts/m4-compose.sh down` | Pass; containers and network removed, named volumes preserved | Local cleanup after baseline |
| `shasum -a 256 var/milestone4/420-verified-schema.json` | Matches the release lock: `b3fe90343ba091f52ad73e4e065cf08ed3f5acff840967f757f818f6f10bf1c5` | Local file check during Stage 1 redo; no cloud call |
| Review `var/kubernetes/release-lock.yaml` against this record | Vertex endpoint/deployment/model version and pinned RAG manifest/snapshot identifiers still match the recorded baseline | Local metadata review; current live cloud state must be rechecked before GKE deployment |

Historical evidence reviewed: November 17 live orchestrator/RAG captures in `docs/evidence/milestone4/` and November 22 Research Desk proposal/chat PDFs. The November 17 orchestrator capture reported prediction available, retrieval available, report generated, and no warnings. The RAG capture reported embedded Chroma build `rag-20261101-174719-62c46847`, 21,127 records. The November 22 Desk exports show proposal and chat pages; some Council responses were partial. The fresh Stage 1 check above used the current checkout and live local stack; it did not inspect citation quality or partial-error rendering.

### Selected release identifiers

The working release tuple is in ignored `var/kubernetes/release-lock.yaml`. Vertex endpoint: `projects/apcomp-215-508000/locations/us-central1/endpoints/5100498651566833664`; deployed model `777032014174879744` at 100% traffic; registered model `4633984663994499072@1`; schema digest above. RAG manifest: `gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json#1794127841762576`; snapshot generation `1794127841479918`, SHA-256 above; collection `nyc_landmarks`, Chroma 1.5.9, 1,127 rules and 20,000 permits. Serving image digests are not yet selected.

### Stage 1 redo and next action

The three architecture, sizing, and cloud-environment documents now follow the execution plan's topology. `sizing.md` carries initial requests for one Desk, one orchestrator, one resolver, and one embedded RAG pod: 950m CPU, 1,152 MiB memory, and 1,408 MiB ephemeral storage in total. The planned 1 → 2 → 1 resolver scaling demonstration adds 100m CPU, 128 MiB memory, and 128 MiB ephemeral storage at its peak. These numbers are starting values from the recorded near-idle sample and RAG archive/index sizes, not measured peaks. Revise them if local or GKE behavior requires it.

Stage 2 implementation and checks are recorded below. Stage 3 builds and tests the one-cluster Kustomize package in kind. Preserve Compose behavior and use the release lock for artifact selection.

Before Stage 4, rerun `python3 scripts/ms4-desk/classifier_schema.py --refresh` to confirm the traffic-serving model and schema, verify the pinned RAG publication, and check the registry, cluster, address, IAM, network, and quotas through service-specific APIs. Select a cluster configuration and obtain a current cost estimate and spending ceiling before resource creation. Stage 4 must also inspect citations and visible partial errors during its live public proposal/chat check. DNS, TLS, a second cluster, a Chroma PVC, and a shared Desk state store are not prerequisites for this release.

## Stage 2 — Kubernetes service compatibility (2026-12-01)

**Status: complete for the application and image gate; Stage 3 kind packaging is next.** No cloud resource was created. The image digests in the release lock remain unset until the Stage 4 registry push.

### Changed files

- `services/research_desk/app.py`, `services/orchestrator/app.py`, `services/property_resolver/app.py`, `services/rag_service/src/app.py`, `services/rag_service/start-cloud-run.sh`, and `services/rag_service/Dockerfile`
- `.dockerignore`, `services/research_desk/.dockerignore`, and `docker-compose.yml`
- `services/research_desk/tests/test_gateway.py`, `tests/orchestrator/unit/test_kubernetes_readiness.py`, `tests/rag_service/unit/test_kubernetes_readiness.py`, and `tests/rag_service/integration/test_rag_api.py`
- `docs/kubernetes/runtime-configuration.md` and this status record

`LANDMARKERS_DEPLOYMENT=kubernetes` requires explicit internal service URLs, Vertex project/location/endpoint, and a mounted schema path and SHA-256. Orchestrator readiness returns 503 for a missing or changed schema; the process liveness route remains independent. RAG startup requires the pinned manifest and expected index/snapshot identities. Its readiness compares the restored receipt and live collection to those identities; a bad index returns 503 while process liveness remains available. Desk and resolver expose separate liveness/readiness routes. The RAG image defaults to UID/GID 10001 with a writable temporary home/cache. Local Compose overrides that UID to read the operator-owned ADC mount and keeps its existing service defaults.

### Checks and evidence

| Command / evidence | Result | Type |
| --- | --- | --- |
| `python3 scripts/ms4-desk/classifier_schema.py --refresh` | Pass; deployed model `777032014174879744` still receives traffic for registered model `4633984663994499072@1`; existing verified schema retained | Live, read-only Vertex/GCS metadata; no prediction |
| Orchestrator unit/integration suite | 10 passed, including strict route and schema-readiness checks | Local fixture/mocked tests |
| Research Desk suite | 55 passed, including old-result 404 and new analysis after simulated restart | Local fixture/mocked tests |
| Property resolver unit/integration suite | 21 passed | Local fixture/mocked tests |
| RAG unit/integration suite in `landmarkers-ms4-rag_service:latest` | 86 passed, including pinned restore identity and liveness/readiness separation | Linux image, fixture/mocked tests |
| `docker compose build research-desk orchestrator property_resolver rag_service` and final image rebuilds | Pass; all four images built | Local Docker; no cloud publish |
| Built orchestrator image with read-only verified schema mount and explicit Kubernetes environment | `readyz()` returned OK for the release schema | Local Docker; no cloud call |
| `LANDMARKERS_UID=501 LANDMARKERS_GID=20 docker compose up --no-build --wait -d` | Four services became healthy, including RAG after restore; final Desk/orchestrator images were recreated and healthy | Local Compose; live GCS snapshot restore |
| `bash scripts/m4-compose.sh check` | Pass on final images: Desk/resolver/orchestrator healthy; RAG build `rag-20261101-174719-62c46847`, 21,127 records; retrieval returned 2 rule and 2 permit matches | Local Compose with restored index; no Gemini/Vertex inference |

The Kustomize and kind work from that next action is recorded under Stage 3 below. The public GKE path, Workload Identity grants, and public live proposal/chat still belong to Stage 4.

## Stage 3 — local Kubernetes package and kind verification (2026-12-02)

**Status: complete.** One local kind cluster ran the four existing images. The checked-in base has four Deployments and Services, one replica each, and only the kind overlay exposes Desk through a NodePort. No GKE resources were created. The local cluster remains available for inspection; `deployment/scripts/delete-kind.sh` removes it when no longer needed.

### Changed files

- `deployment/kind.yaml`, `deployment/k8s/base/`, `deployment/k8s/kind/`, `deployment/scripts/`, and `deployment/README.md`
- `.gitignore` for the ignored, content-tagged kind overlay; `docs/kubernetes/runtime-configuration.md`, `cloud-environments.md`, `sizing.md`, and this status record

The deploy script compares the base ConfigMap and mounted schema to the ignored release lock, builds the four images, tags them from their image-layer content, loads them into kind, and creates a kind-only ADC Secret. It does not put the credential file in Git or any image. The orchestrator receives the verified schema ConfigMap and the existing prepared-building GCS bucket/prefix settings. RAG uses the existing restore command, UID 10001, and ephemeral pod storage. The generated image-tag overlay and browser/verification state are ignored under `deployment/k8s/kind-generated/` and `var/kubernetes/`.

### Commands and results

| Command / evidence | Result | Type |
| --- | --- | --- |
| `python3 deployment/scripts/check-release.py`, `kubectl kustomize deployment/k8s/base`, `kubectl kustomize deployment/k8s/kind` | Release schema and pinned RAG identifiers matched; base/kind manifests rendered as four workloads; only Desk is NodePort in kind | Local files, no cloud call |
| `deployment/scripts/create-kind.sh` | Created one `kind-landmarkers` cluster; control-plane node Ready on Kubernetes v1.36.4 | Local Docker/kind |
| `deployment/scripts/deploy-kind.sh` | Four content-tagged images loaded and all four Deployments reached 1/1 Ready. Final tags: Desk `sha-34f753c3fda5`, orchestrator `sha-cf4336451ee0`, resolver `sha-f4879b2aab84`, RAG `sha-84ae3eae9e42` | Local Docker/kind; RAG restored from live GCS |
| `deployment/scripts/verify-kind.sh` | Rendered manifest gate passed; resolver resolved the sample address; RAG reported embedded build `rag-20261101-174719-62c46847`, 21,127 records, 2 rule and 2 permit matches; Desk page/assets, proposal, saved result, and follow-up chat returned HTTP 200 with prediction available | Live kind path: NYC GeoSearch, GCS, Vertex, Gemini |
| RAG pod deletion and `rollout status` in `verify-kind.sh` | Replacement pod restored and became Ready; same build/count and retrieval results | Live GCS restore in kind |
| Desk pod deletion and `rollout status` in `verify-kind.sh` | Old analysis returned HTTP 404; new proposal, saved result, and follow-up chat returned HTTP 200; all four final pods 1/1 Ready with zero restarts | Live kind path: NYC GeoSearch, GCS, Vertex, Gemini |
| `python3 deployment/scripts/browser-kind.py` | Headless Chrome enabled the live form, submitted the prefilled proposal, rendered its result, and enabled chat; ignored screenshot at `var/kubernetes/kind-browser.png` | Real browser, live kind path; one additional Vertex/RAG request |
| `kubectl exec deploy/rag-service -- id; du -sh ...` | UID/GID 10001; 124 MB restored directory and 167 MB cache in the running pod | Live running-pod sample, not peak restore usage |

Two local deployment mistakes were fixed during the rehearsal: the deploy script now works with macOS Bash 3.2 and writes its generated overlay beside the checked-in kind overlay; the kind ADC mount now uses `/etc/landmarkers` so it cannot cover the schema mount at `/run/landmarkers`. The first live proposal exposed a missing `GCS_MODEL_BUCKET` setting, which made the orchestrator look for a CSV excluded from the image. The base now supplies the existing `landmarkersai/datasets/prepared/` GCS source. Stage 4 Workload Identity must grant the orchestrator read access to that prepared-building object in addition to Vertex access.

The Stage 2 service suites remain the relevant fixture/mocked regression evidence; this stage changed deployment configuration and exercised the actual four images through Kubernetes. The GKE public Gateway, registry image digests, Workload Identity, final cost estimate, and public live proposal/chat are Stage 4 work. The local kind run used real Google services; the optional `KIND_OFFLINE=1` browser-fixture path is documented but was not used for this evidence.

## Stage 4 — public GKE deployment (2026-12-02 ET / 2026-12-03 UTC)

**Status: complete.** One zonal Standard cluster `landmarkers` runs four digest-pinned workloads in `apcomp-215-508000`, `us-central1-a`, context `gke_apcomp-215-508000_us-central1-a_landmarkers`, namespace `landmarkers`. Public Desk URL: **http://34.49.52.74/**. The three backends have ClusterIP Services and no public route. The Gateway is HTTP because this release has no selected DNS name or certificate.

Before creation, direct service inventory found the existing `landmarkersai` Artifact Registry repository, default `us-central1` subnet, and service accounts, but no cluster or reserved address. The team approved a $220/month ceiling for the new infrastructure. The provisional 730-hour estimate is $150–$220/month for two fixed e2-standard-2 nodes, 100 GB total standard boot disk, one zonal GKE management fee, and one external HTTP load balancer; the GKE free-tier management credit may reduce it. Gemini/Vertex inference, network transfer, and storage usage vary separately. Pricing references: [GKE](https://cloud.google.com/kubernetes-engine/pricing), [Compute](https://cloud.google.com/products/compute/pricing), [disk](https://cloud.google.com/compute/disks-image-pricing), [load balancing](https://cloud.google.com/load-balancing/pricing). The estimate is not a billing hard cap.

The cluster has two fixed `e2-standard-2` nodes with 50 GB `pd-standard` boot disks each, Workload Identity Federation, and the Gateway API. The existing registry and bucket are reused. The node service account has registry reader access. Pod identities are scoped by Kubernetes service account: Desk has Vertex access; orchestrator has Vertex plus bucket object read; RAG has Vertex plus bucket object read; resolver has no cloud IAM grant. GKE mounts no local ADC Secret. `deployment/k8s/gke/` is the checked-in overlay; `deployment/k8s/gke-generated/` pins image digests and is ignored.

| Workload | Immutable image digest |
| --- | --- |
| Research Desk | `sha256:16b48ede1c93e82d9c49f43e73bc6a09e1161a3912e6cca2937c1c4e7628ddae` |
| Orchestrator | `sha256:741806d44a4c8f04d8dec29ce90e62eed06979d57464d3565a4ee84654a9a5e2` |
| Property resolver | `sha256:1afd15059152529301bee24d1505b00ffc4da6ffd8f52aa1f557e19e692ee78a` |
| RAG service | `sha256:c341b3ad36ab89db83597a9d163701dd33a8008258b8da904595200eac2e820e` |

The live Vertex refresh confirmed model `4633984663994499072@1` and the existing verified schema SHA-256 `b3fe90343ba091f52ad73e4e065cf08ed3f5acff840967f757f818f6f10bf1c5`. The pinned RAG manifest generation `1794127841762576` and snapshot generation `1794127841479918` were rechecked. Inside GKE, RAG reported build `rag-20261101-174719-62c46847` and 21,127 records; the resolver resolved the sample address. All four Deployments reached 1/1 Ready with zero restarts. Through the public IP, the page, live proposal, saved result, and follow-up chat returned HTTP 200; prediction and retrieval were available, the report was generated with four sources and no warnings. The verification printed only an analysis ID and status, without proposal text or credentials.

The resolver scaling demonstration ran 1/1 → 2/2 → 1/1 Ready. Resolver requests and the public Desk route worked at two and one replicas. Exact commands and UTC pod/deployment output are in [scaling evidence](../evidence/milestone4/gke-scale-20261203T033445Z.txt). Two setup defects were fixed during the rollout: the node identity needed registry reader access, and the GKE overlay needed an explicit namespace for its Gateway. The misplaced empty default-namespace Gateway was removed. The first public request arrived during load balancer propagation; the final route served Desk successfully.

The final public smoke check returned HTTP 200 for `/` and `/api/config` in live mode. All four Deployments were 1/1 Ready; the one Gateway in `landmarkers` reported `Programmed=True` at `34.49.52.74`, with one HTTPRoute. Redeploy and rollback commands, usage, and limitations are in [deployment README](../../deployment/README.md).

**Shutdown for team testing pause, December 2, 2026 ET:** The user requested that the public deployment be removed pending a redeploy plan. The HTTPRoute and Gateway were deleted first, followed by the GKE cluster and reserved address. The Stage 4 results above are historical evidence; the old public URL is no longer the active app URL. The existing Artifact Registry images, release lock, and checked-in deployment scripts remain available for redeploy. Follow the [deployment README](../../deployment/README.md) when the team decides to bring it back.

**Domain preparation, December 4, 2026 ET:** The team registered `landmarkersai.com` with Cloudflare. Public DNS delegates to Cloudflare and has no A record yet. Certificate Manager was enabled in the existing project; DNS authorization `landmarkersai-com`, Google-managed certificate `landmarkersai-com`, and certificate map `landmarkersai-com-map` were created. The certificate is `PROVISIONING` until the team adds the DNS authorization CNAME listed in the [deployment README](../../deployment/README.md). The checked-in GKE Gateway now uses HTTPS for this hostname, and Desk marks its session cookie `Secure` behind Gateway TLS termination. No GKE cluster or public app was recreated during this preparation. The next redeploy needs fresh image digests and a new A record pointing to its reserved IP.
