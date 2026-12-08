#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
cluster=landmarkers
context="kind-${cluster}"
namespace=landmarkers
command -v kind >/dev/null || { echo 'Install kind before deploying locally.' >&2; exit 1; }
uv run --project deployment --locked python deployment/scripts/check-release.py
kubectl --context "$context" cluster-info >/dev/null

# Keep operator credentials outside the source tree and image layers. This Secret exists only in kind.
adc=${LANDMARKERS_ADC_FILE:-${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}/application_default_credentials.json}
[[ -r "$adc" ]] || { echo 'Set LANDMARKERS_ADC_FILE to readable local ADC credentials.' >&2; exit 1; }
kubectl --context "$context" apply -f deployment/k8s/base/namespace.yaml
kubectl --context "$context" -n "$namespace" create secret generic google-adc \
  --from-file="adc.json=$adc" --dry-run=client -o yaml |
  kubectl --context "$context" -n "$namespace" apply -f -
kubectl --context "$context" -n "$namespace" create configmap classifier-schema \
  --from-file="classifier-schema.json=deployment/releases/production/classifier-schema.json" --dry-run=client -o yaml |
  kubectl --context "$context" -n "$namespace" apply -f -

if [[ ${SKIP_BUILD:-0} != 1 ]]; then
  docker compose build research-desk orchestrator property_resolver rag_service
fi
services=(research-desk orchestrator property-resolver rag-service)
sources=(landmarkers-ms4-research-desk:latest landmarkers-ms4-orchestrator:latest landmarkers-ms4-property_resolver:latest landmarkers-ms4-rag_service:latest)
tags=()
for i in "${!services[@]}"; do
  digest=$(docker image inspect "${sources[$i]}" --format '{{json .RootFS.Layers}}' | shasum -a 256)
  digest=${digest%% *}
  tags[$i]="sha-${digest:0:12}"
  docker tag "${sources[$i]}" "landmarkers/${services[$i]}:${tags[$i]}"
  kind load docker-image "landmarkers/${services[$i]}:${tags[$i]}" --name "$cluster"
done

# The generated overlay pins the local image contents without changing checked-in manifests.
generated=deployment/k8s/kind-generated
mkdir -p "$generated"
cat >"$generated/kustomization.yaml" <<YAML
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../kind
images:
  - name: landmarkers/research-desk
    newTag: ${tags[0]}
  - name: landmarkers/orchestrator
    newTag: ${tags[1]}
  - name: landmarkers/property-resolver
    newTag: ${tags[2]}
  - name: landmarkers/rag-service
    newTag: ${tags[3]}
YAML
if [[ ${KIND_OFFLINE:-0} == 1 ]]; then
  cat >>"$generated/kustomization.yaml" <<'YAML'
patches:
  - target: {kind: Deployment, name: research-desk}
    patch: |-
      - op: replace
        path: /spec/template/spec/containers/0/env/0/value
        value: offline
      - op: replace
        path: /spec/template/spec/containers/0/env/1/value
        value: demo
YAML
fi
raw=$(mktemp)
rendered=$(mktemp)
trap 'rm -f "$raw" "$rendered"' EXIT
kubectl --context "$context" kustomize "$generated" >"$raw"
render_opts=()
if [[ ${KIND_OFFLINE:-0} == 1 ]]; then render_opts+=(--kind-offline); fi
uv run --project deployment --locked python deployment/scripts/render-locked.py "$raw" "$rendered" "${render_opts[@]}"
kubectl --context "$context" apply -f "$rendered"
for service in property-resolver rag-service orchestrator research-desk; do
  kubectl --context "$context" -n "$namespace" rollout status "deployment/$service" --timeout=600s
done
echo "Local Desk: http://127.0.0.1:18110/"
echo "Image tags: ${tags[*]}"
