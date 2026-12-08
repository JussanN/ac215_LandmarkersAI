# LandmarkersAI Kubernetes execution plan

## Goal and scope

Deploy the existing Research Desk application to **one GKE cluster** and show that a service can be scaled up and down while the public application still works. Provide the public URL and the commands plus screenshots or logs for the December 14, 2026 showcase; submit the Kubernetes evidence by December 15. The Milestone 5 CI/CD and ML workflow objectives are separate work.

Use `/Users/meghanz/cheese-app-v3/src/deployment/` as a guide for a local kind test, Kustomize base and GKE overlays, image publishing, one GKE cluster, and a public Gateway. Reuse LandmarkersAI's working application design. The cheese app's separate Chroma server, chat bucket, HPA, VM tutorial, and load test are not needed for this deployment.

```text
Public Gateway → Research Desk → orchestrator → property-resolver → NYC GeoSearch
                                       └──────→ rag-service (embedded Chroma)
orchestrator → existing Vertex AI endpoint
Research Desk and RAG → Gemini
RAG startup → pinned GCS snapshot → ephemeral pod storage
```

The four Kubernetes workloads are `research-desk`, `orchestrator`, `property-resolver`, and `rag-service`. Vertex AI and Gemini stay outside the cluster. Start each workload with one replica. Desk stores analyses and chat turns in process memory; a Desk restart loses them, and the user must run the analysis again. RAG restores its pinned snapshot when its pod starts. These are known limitations for the first release, not reasons to add shared storage, a PVC, or another service. Scale the stateless resolver for the course demonstration. No HPA is needed for that manual demonstration.

Keep the existing verified Vertex schema and pinned RAG manifest/snapshot in the release record. Do not silently switch either artifact during deployment. Use the existing `services/rag_service/start-cloud-run.sh` restore path, or a renamed copy with the same behavior, as the RAG container command.

## Working rule

Read `docs/kubernetes/STAGE_STATUS.md` first and reuse completed checks rather than repeating them. Record changed files, commands and results, whether checks used fixtures or live Google services, and the next action. Stage 1 documentation cleanup and Stage 2 implementation can proceed together. Do not create cloud resources before Stage 4.

## Stage 1 — Carry forward the verified baseline

The existing Stage 1 work has already verified the Vertex model/schema, RAG manifest, and a live proposal/chat path. That evidence is enough to begin Stage 2. Reuse it from `docs/kubernetes/STAGE_STATUS.md` and the ignored `var/kubernetes/release-lock.yaml`; do not rerun live checks without a reason.

1. Remove old two-cluster, separate Chroma, and shared Desk storage assumptions from `docs/kubernetes/current-architecture.md`, `docs/kubernetes/sizing.md`, and `docs/kubernetes/cloud-environments.md`. Keep the useful baseline facts already recorded.
2. Use the observed container sizes and RAG restore behavior to choose initial pod requests and enough temporary disk for the restore. Adjust them if the kind or GKE deployment shows a problem; a separate measurement exercise is not required.
3. Before the GKE deployment, confirm that the release record still selects the intended Vertex model/schema and pinned RAG publication. Check whether a suitable cluster, registry, and public address already exist so they can be reused. A DNS name or TLS certificate is not a prerequisite for the cheese app's public IP route.

**Result:** the recorded baseline is reused and the documents no longer direct work toward the old topology. This cleanup does not block Stage 2.

## Stage 2 — Make the four services run in Kubernetes

1. Add explicit Kubernetes configuration for the Desk-to-orchestrator URL, orchestrator-to-resolver and RAG URLs, Vertex endpoint/project/location, schema file path, and RAG manifest URI/generation. Keep the working Compose defaults for local use. A missing or incompatible schema or RAG artifact must fail startup/readiness rather than route to an old service.
2. Reuse `scripts/ms4-desk/classifier_schema.py --refresh` to verify the model receiving Vertex traffic and generate the schema file before deployment. Mount that file into orchestrator; do not fetch it on every request.
3. Give each service a process liveness check and a readiness check. RAG is Ready only after its embedded index is restored and verified. Allow enough startup time for that restore. Keep Desk at one worker and one pod, and test/document its existing result-unavailable response after restart.
4. Make the four images run without local credential files. Give RAG a writable temporary directory and cache under a fixed non-root user. Exclude `.env`, ADC files, `var/`, local datasets, and caches from production image build contexts.

**Gate:** relevant existing and targeted tests pass, Compose still works, and a wrong schema or snapshot cannot be served as a healthy pod.

## Stage 3 — Test the Kubernetes package locally

Create only the deployment pieces needed for this application:

```text
deployment/
  kind.yaml
  k8s/base/       # namespace, configuration, four Deployments and Services
  k8s/kind/       # local image names and public port
  k8s/gke/        # one public Gateway for Desk, added in Stage 4
  scripts/        # create-kind, deploy-kind, verify-kind, delete-kind
```

1. Build the existing four service Dockerfiles with repeatable image tags. Use the RAG restore/start command; do not add a Chroma StatefulSet, restore Job, PVC, or fifth image.
2. Add Kustomize base and kind overlays with internal ClusterIP Services for orchestrator, resolver, and RAG. Make only Desk reachable from outside. Mount the verified classifier schema in orchestrator. Give RAG enough ephemeral storage and startup time for its snapshot restore. Keep Desk and RAG at one replica.
3. Create a kind cluster, load the four images, and run a browser/API smoke test: page, proposal, saved result, follow-up chat, internal resolver and RAG responses, and RAG index identity/count. Use fixtures for unavailable providers and label that evidence as offline. If live credentials are used locally, keep them out of Git and images.
4. Replace the RAG pod and confirm it restores and becomes Ready again. Replace Desk and confirm the old result becomes unavailable while a new analysis works. Check the rendered manifests and run relevant existing tests.

**Gate:** all four images run in kind; routing and probes work; the browser path passes; the documented restart behavior is observed. Record any checks that still need live GCP access.

## Stage 4 — Deploy and demonstrate on one GKE cluster

1. Recheck the chosen project's existing registry, cluster, address, identity, and network access. If the cluster or address is missing, create only what the single-cluster deployment needs. The cheese app's Pulumi `deploy_base`, `deploy_images`, and `deploy_k8s` folders are examples; reuse existing registry and bucket resources rather than creating replacements. Check the likely cost of running the cluster before creating it.
2. Push the four images to Artifact Registry and record their immutable digests. Configure Workload Identity so Desk and RAG can call Gemini, orchestrator can call Vertex, and RAG can read the pinned GCS snapshot. Give the resolver cloud access only if its code needs it. Do not mount local ADC JSON in GKE.
3. Use the same Kustomize base tested in kind. Set the selected project, internal Service URLs, image digests, verified schema, and RAG manifest generation. Expose Desk through one GKE Gateway at a public URL, as in the cheese app. Keep the three backend Services private. Use a DNS name and HTTPS only if the team already has them or chooses to add them; the Milestone 5 Kubernetes requirement does not specify either.
4. Deploy to the one cluster. Wait for the RAG restore and all four Deployments to become Ready. Through the public URL, run one **live** proposal, retrieve its saved result, and ask a follow-up question. Check the selected Vertex model/schema, RAG build ID/count, citations, and visible errors. Save the URL and results without credentials or proposal text in logs.
5. Demonstrate manual scaling of `property-resolver`. Record its initial Ready pod count, run `kubectl scale deployment/property-resolver --replicas=2` in the selected context/namespace, wait for two Ready pods, and check a resolver request and the public Desk route. Scale back to one, wait for Ready, and repeat the request. Save the exact commands and timestamped `kubectl get deployment,pods` output or screenshots. The exact counts are a reproducible example; the rubric requires an up/down demonstration, not a particular number.
6. Add short README instructions for deployment, the public URL, usage, and known limitations. Record the image digests, schema/snapshot identities, cluster/context, test results, scaling evidence, and basic redeploy/rollback commands in `docs/kubernetes/STAGE_STATUS.md`. Run a final public smoke check before the showcase.

**Gate:** the public GKE application completes a real proposal and follow-up chat; only Desk is publicly routed; Vertex/RAG match the release record; scaling up and down is documented with working requests; the URL and evidence are ready for the showcase.

## What this plan does not add

No second GKE cluster, staging/production split, required DNS or TLS purchase, separate Chroma service/PVC/restore Job, shared Desk data store, HPA, or new model-serving pod. Those changes can be considered later if the application needs them. This plan covers the Kubernetes objective; the rubric's CI/CD, ML workflow, video, blog post, and peer forms remain separate deliverables.
