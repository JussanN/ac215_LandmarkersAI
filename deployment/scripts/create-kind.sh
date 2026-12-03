#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cluster=landmarkers
command -v kind >/dev/null || { echo 'Install kind before creating the local cluster.' >&2; exit 1; }
if kind get clusters | grep -Fxq "$cluster"; then
  echo "kind-${cluster} already exists; reusing it."
else
  kind create cluster --name "$cluster" --config "$root/deployment/kind.yaml" --wait 180s
fi
kubectl --context "kind-${cluster}" get nodes
