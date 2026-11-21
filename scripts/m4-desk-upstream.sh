#!/usr/bin/env bash
# Companion to scripts/m4-run-rag-local.sh for the existing Liam M4 branch.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
python_bin=${DESK_GATEWAY_PYTHON:-"$root/var/milestone4/gateway-env/bin/python"}
if [[ ! -x "$python_bin" ]]; then
  if [[ -n ${DESK_GATEWAY_PYTHON:-} ]]; then
    echo "DESK_GATEWAY_PYTHON must point to an executable gateway interpreter." >&2
    exit 2
  fi
  uv venv --python 3.12 var/milestone4/gateway-env
  uv pip install --python var/milestone4/gateway-env/bin/python -r services/orchestrator/pyproject.toml
  python_bin="$root/var/milestone4/gateway-env/bin/python"
fi
export GOOGLE_CLOUD_PROJECT="${GOOGLE_CLOUD_PROJECT:-apcomp-215-508000}"
export GCS_MODEL_BUCKET="${GCS_MODEL_BUCKET:-landmarkersai}"
export GCS_DATASET_PREFIX="${GCS_DATASET_PREFIX:-datasets/prepared/}"
export PROPERTY_RESOLVER_URL=http://127.0.0.1:18000/resolve
export RAG_SERVICE_URL=http://127.0.0.1:18001/query
"$python_bin" - <<'PY'
import socket
for port in (18000, 18080):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            raise SystemExit(f"Port {port} already has a server. Reuse the running MS4 stack, or stop it before starting this helper.")
    except ConnectionRefusedError:
        continue
PY

"$python_bin" -m uvicorn services.property_resolver.app:app --host 127.0.0.1 --port 18000 &
resolver_pid=$!
"$python_bin" -m uvicorn services.orchestrator.app:app --host 127.0.0.1 --port 18080 &
gateway_pid=$!
cleanup() {
  kill "$resolver_pid" "$gateway_pid" 2>/dev/null || true
  wait "$resolver_pid" "$gateway_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
wait -n "$resolver_pid" "$gateway_pid"
