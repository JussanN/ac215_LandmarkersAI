#!/usr/bin/env bash
# Run from the team's MS4 checkout. Ctrl+C stops both local API processes.
set -euo pipefail
kit=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(git rev-parse --show-toplevel)
cd "$root"
if [[ ! -f scripts/m4-desk-upstream.sh || ! -f services/orchestrator/app.py ]]; then
  echo "Start from the LandmarkersAI MS4 Research Desk checkout." >&2
  exit 2
fi
if ! grep -q 'LANDMARKERS_CLASSIFIER_SCHEMA' services/orchestrator/app.py; then
  echo "This checkout lacks the front-facade classifier adapter." >&2
  exit 2
fi
python3 "$kit/classifier_schema.py" "$@"
export LANDMARKERS_CLASSIFIER_SCHEMA="$root/var/milestone4/420-verified-schema.json"
local_bypass="127.0.0.1,localhost,${no_proxy:-},${NO_PROXY:-}"
export NO_PROXY="$local_bypass" no_proxy="$local_bypass"
exec bash scripts/m4-desk-upstream.sh
