# Initial sizing for one GKE cluster (2026-12-01)

These are starting requests and limits for the four-workload release, not peak measurements or a capacity approval. Use them in the Kustomize base, then adjust if kind or GKE shows eviction, throttling, slow restore, or insufficient node disk. Begin with one replica of each workload; scale only the stateless resolver for the demonstration. No PVC or separate Chroma pod is required.

## Observed baseline

| Input | Stage 1 observation | Limit |
| --- | --- | --- |
| Local image sizes | Desk 344 MB; orchestrator 3.5 GB; resolver 808 MB; RAG 1.68 GB | Local image metadata, not compressed registry pull size; Stage 2 may change images |
| RAG snapshot and index | 60,428,230-byte compressed snapshot; local `services/rag_service/chroma_db` 93 MB | Restored pod disk and embedding cache high-water marks are unmeasured |
| Post-request Compose memory | Desk 100.7 MiB; orchestrator 234 MiB; RAG 228.9 MiB; resolver 73.35 MiB | One near-idle sample, not peak or cold-start memory |
| Historical RAG serving | Cloud Run test used 2 GiB memory and 2 CPUs for 21,127 records | Historical allocation, not a measured requirement |
| Representative local request | Live proposal 19.15 s; saved-result fetch under 0.01 s; quick chat 2.51 s | One request without concurrency or cold-start distribution |

## Provisional pod resources

| Workload | CPU request / limit | Memory request / limit | Ephemeral storage request / limit | Basis |
| --- | --- | --- | --- | --- |
| Research Desk | 100m / 500m | 128 MiB / 512 MiB | 128 MiB / 512 MiB | Above 100.7 MiB near-idle sample; one worker and one pod |
| Orchestrator | 250m / 1000m | 384 MiB / 1 GiB | 128 MiB / 512 MiB | Above 234 MiB near-idle sample; image layers consume node disk separately |
| Property resolver | 100m / 500m | 128 MiB / 512 MiB | 128 MiB / 512 MiB | Above 73.35 MiB near-idle sample; allow a second replica during scaling |
| RAG with embedded Chroma | 500m / 2000m | 512 MiB / 2 GiB | 1 GiB / 3 GiB | Restore needs both archive and extracted index plus model cache and temporary files |

The initial four pods request 950m CPU, 1,152 MiB memory, and 1,408 MiB ephemeral storage. With two resolver replicas, requests become 1,050m CPU, 1,280 MiB memory, and 1,536 MiB ephemeral storage. These totals exclude Kubernetes system pods, deployment surge, image layers, logs, and node disk reserves. The four observed images sum to roughly 6.3 GB before shared layers and rollout overlap; verify node disk headroom when selecting the node pool.

RAG's restore script creates a temporary directory under `/tmp`, downloads the pinned archive, and expands the index there. Give its fixed non-root UID a writable `/tmp` and model cache. The 1 GiB request and 3 GiB limit are deliberately above the observed 60 MB archive and 93 MB local index; kind and GKE restore checks should confirm the actual high-water use. Allow at least the Compose 120-second RAG startup grace initially, increasing it if restore needs longer. Readiness must wait for the verified index, not merely an open HTTP port.

The December 2 kind rehearsal observed 124 MB under RAG's restored `/tmp/landmarkers-rag.*` directory and 167 MB in its model cache after live retrieval. These are running-pod samples, not restore-time high-water marks. The 1 GiB ephemeral request and 3 GiB limit were adequate for that run; retain headroom for archive extraction and a cold cache.

## Before creating the GKE cluster

Choose node count, machine type, node disk, and any external load-balancer resources from the rendered manifests and the project's existing network setup. Ensure the pool fits the four pods, two Ready resolver pods during scaling, a deployment surge, and system pods. The older worksheet's $261.72/month subtotal included a Chroma PVC and assumed NAT; it is not a cost estimate for this topology. Obtain a current estimate for the actual cluster and public Gateway, including node disks, traffic, logging, GCS/registry operations, and Vertex/Gemini usage, then agree on a spending ceiling before provisioning.
