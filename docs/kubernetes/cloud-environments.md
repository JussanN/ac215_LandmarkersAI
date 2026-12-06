# Cloud environment inventory and decisions (2026-12-01)

Target project: `apcomp-215-508000`, region `us-central1`. The release uses one GKE cluster and one public Gateway route to Research Desk. A public IP is sufficient; DNS and TLS can be added if the team already has them or elects to do so. The user owns the GCP project/account. No cloud resource was provisioned or changed during Stage 1.

The earlier read-only Cloud Asset Inventory search found the existing `landmarkersai` Artifact Registry repository in `us-central1`, the `landmarkersai` GCS bucket in `us-central1`, a default VPC/subnet, and service accounts for earlier workloads. It found no matching GKE cluster, global address, DNS zone, certificate, or Cloud Router/NAT of the requested asset types. Asset Inventory may be delayed or incomplete; confirm with the relevant service APIs before creating resources. The project also contains unrelated cheese app resources, which are not automatically available for this deployment.

| Item | Current decision or required check |
| --- | --- |
| Cluster | One cluster; exact name, zone or regional choice, node pool, and disk size remain to be selected after checking quota, capacity, and the provisional pod requests in `sizing.md` |
| Registry | Reuse the existing `us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai` repository if service-specific inspection confirms it and push access is granted |
| Snapshot source | Reuse the pinned publication in `gs://landmarkersai`; grant the RAG Workload Identity principal read access |
| Public address and Gateway | Reuse a suitable existing address if confirmed; otherwise create what the single public Desk route needs in Stage 4 |
| DNS and TLS | Optional for the initial public IP route; neither is a Stage 1 blocker |
| Desk state | Process-local only; restarting its single pod loses results and chat turns. No state bucket or shared signing key is required for this release |
| Workload Identity | Desk and RAG need Gemini access; orchestrator needs Vertex access and read access to `gs://landmarkersai/datasets/prepared/lpc_buildings.csv`; RAG needs pinned GCS snapshot access. Confirm whether the resolver requires any Google Cloud permissions before granting them |
| Project permissions | Confirm the operator can inspect/create GKE and Gateway resources, push images, bind Workload Identity, and read the selected Vertex/GCS resources |
| Budget | Billing was enabled in the earlier check; a current estimate and spending ceiling for the actual cluster and Gateway are still needed before creation |

Before Stage 4, compare the reviewed `deployment/releases/production/release-lock.yaml` and schema with the selected serving Vertex model and RAG manifest/snapshot. Reconfirm cluster, address, registry, network, quotas, and IAM through direct service queries. Reuse existing resources where suitable, and create no cloud resources during Stage 1–3.
