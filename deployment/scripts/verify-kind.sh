#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
context=kind-landmarkers
namespace=landmarkers
k() { kubectl --context "$context" -n "$namespace" "$@"; }

uv run --project deployment --locked python deployment/scripts/check-release.py
raw=$(mktemp)
rendered=$(mktemp)
trap 'rm -f "$raw" "$rendered"' EXIT
kubectl --context "$context" kustomize deployment/k8s/kind-generated >"$raw"
render_opts=()
if [[ ${KIND_OFFLINE:-0} == 1 ]] || rg -q 'value: demo' deployment/k8s/kind-generated/kustomization.yaml; then
  render_opts+=(--kind-offline)
fi
uv run --project deployment --locked python deployment/scripts/render-locked.py "$raw" "$rendered" "${render_opts[@]}"
uv run --project deployment --locked python - "$rendered" <<'PY'
import sys
import yaml
docs=list(yaml.safe_load_all(open(sys.argv[1])))
deployments={d['metadata']['name']: d for d in docs if d['kind']=='Deployment'}
services={d['metadata']['name']: d for d in docs if d['kind']=='Service'}
assert set(deployments)==set(services)=={'research-desk','orchestrator','property-resolver','rag-service'}
assert services['research-desk']['spec']['type']=='NodePort'
assert all(services[name]['spec']['type']=='ClusterIP' for name in services if name!='research-desk')
for name, deployment in deployments.items():
    assert deployment['spec']['replicas']==1, name
    container=deployment['spec']['template']['spec']['containers'][0]
    assert container['livenessProbe'] and container['readinessProbe'], name
    assert container['image'].startswith('landmarkers/'+name+':sha-'), name
print('Rendered manifests: four pinned images, four probes, only Desk externally exposed')
PY
for service in property-resolver rag-service orchestrator research-desk; do
  k rollout status "deployment/$service" --timeout=600s
done
date -u '+Initial pods: %Y-%m-%dT%H:%M:%SZ'
k get deployment,pods
python3 deployment/scripts/verify-kind.py baseline

old_rag=$(k get pods -l app=rag-service -o jsonpath='{.items[0].metadata.name}')
k delete pod "$old_rag" --wait=true
k rollout status deployment/rag-service --timeout=600s
new_rag=$(k get pods -l app=rag-service -o jsonpath='{.items[0].metadata.name}')
[[ "$old_rag" != "$new_rag" ]]
python3 deployment/scripts/verify-kind.py private
echo "RAG pod restored after replacement: $old_rag -> $new_rag"

old_desk=$(k get pods -l app=research-desk -o jsonpath='{.items[0].metadata.name}')
k delete pod "$old_desk" --wait=true
k rollout status deployment/research-desk --timeout=300s
new_desk=$(k get pods -l app=research-desk -o jsonpath='{.items[0].metadata.name}')
[[ "$old_desk" != "$new_desk" ]]
python3 deployment/scripts/verify-kind.py after-desk
echo "Desk pod replaced; old result unavailable and new analysis succeeded: $old_desk -> $new_desk"
date -u '+Final pods: %Y-%m-%dT%H:%M:%SZ'
k get deployment,pods
