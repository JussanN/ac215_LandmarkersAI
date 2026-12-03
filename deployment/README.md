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

The schema ConfigMap and ADC Secret are created outside the checked-in Kustomize package. The GKE overlay in Stage 4 must replace the local ADC Secret with Workload Identity and use immutable Artifact Registry image digests. Do not apply the kind overlay to GKE.
