#!/usr/bin/env bash
# Run from any directory. Prefer the gateway environment already used for MS4.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
action=${1:-demo}
case "$action" in
  demo|live|test) ;;
  *) echo "Usage: bash scripts/m4-research-desk.sh [demo|live|test]" >&2; exit 2 ;;
esac

requirements=services/research_desk/requirements.txt
imports="import fastapi, httpx, pydantic, uvicorn"
if [[ $action == live ]]; then
  imports+="; from google import genai"
  requirements=services/research_desk/requirements-live.txt
fi
gateway_python="$root/var/milestone4/gateway-env/bin/python"
if [[ -n ${DESK_PYTHON:-} ]]; then
  runner=("$DESK_PYTHON")
elif [[ -x "$gateway_python" ]] && "$gateway_python" -c "$imports" 2>/dev/null; then
  runner=("$gateway_python")
else
  runner=(uv run --no-project --python 3.12 --with-requirements "$requirements" python)
fi

if [[ $action == test ]]; then
  export DESK_MODE=demo
  exec "${runner[@]}" -m unittest discover -s services/research_desk/tests -p 'test_*.py' -v
fi
export DESK_MODE="$action"
if [[ $action == live ]]; then
  export DESK_ANALYZE_URL="${DESK_ANALYZE_URL:-http://127.0.0.1:18080/analyze}"
  echo "Research Desk will send proposals to $DESK_ANALYZE_URL"
fi
port=${DESK_PORT:-18100}
echo "Open http://127.0.0.1:$port/ ($action). Ctrl+C stops this web service."
exec "${runner[@]}" -m uvicorn services.research_desk.app:app --host 127.0.0.1 --port "$port" --workers 1
