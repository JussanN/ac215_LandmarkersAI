#!/usr/bin/env bash
# Run from the user's existing MS4 working tree. All service processes stay in the foreground.
set -euo pipefail
kit=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mode=${1:-help}
if (( $# > 0 )); then shift; fi
if [[ $mode == help ]]; then
  echo 'Usage: bash scripts/ms4-desk/run.sh {rag|upstream|desk|all|check|test|grade} [arguments]'
  exit 0
fi
cd "$(git rev-parse --show-toplevel)"
if [[ ! -f services/research_desk/app.py || ! -f scripts/m4-run-rag-local.sh ]]; then
  echo 'Run inside the LandmarkersAI MS4 Research Desk checkout.' >&2
  exit 2
fi
export NO_PROXY="localhost,127.0.0.1,${NO_PROXY:-}"
export no_proxy="localhost,127.0.0.1,${no_proxy:-}"
export GOOGLE_CLOUD_PROJECT=apcomp-215-508000
export M4_ADC_FILE="${M4_ADC_FILE:-${GOOGLE_APPLICATION_CREDENTIALS:-$HOME/.config/gcloud/application_default_credentials.json}}"
export GOOGLE_APPLICATION_CREDENTIALS="$M4_ADC_FILE"
export M4_RAG_PORT=18001
export DESK_PORT=18100
case $mode in
  rag)
    echo 'Checking Docker in WSL (10 seconds)...'
    if ! timeout -k 2s 10s docker ps >/dev/null; then
      echo 'Docker did not answer. Start Docker Desktop; verify Linux containers / WSL integration before starting RAG.' >&2
      exit 1
    fi
    if ! test -r "$M4_ADC_FILE"; then
      echo 'The local ADC file is missing. In WSL, run gcloud auth application-default login or select the existing ADC file with M4_ADC_FILE.' >&2
      exit 1
    fi
    exec bash scripts/m4-run-rag-local.sh
    ;;
  upstream)
    exec bash "$kit/start-upstream.sh" "$@"
    ;;
  desk)
    if [[ ! -f services/research_desk/ui/door-check.html ]]; then
      echo 'The paired test page is missing from this checkout.' >&2
      exit 1
    fi
    export DESK_PROJECT="$GOOGLE_CLOUD_PROJECT"
    export DESK_ANALYZE_URL=http://127.0.0.1:18080/analyze
    export DESK_LOCATION=global
    export DESK_ANALYST_MODEL="${DESK_ANALYST_MODEL:-gemini-3.1-flash-lite}"
    export DESK_REVIEWER_MODEL="${DESK_REVIEWER_MODEL:-gemini-3.5-flash}"
    export DESK_CRITIC_MODEL="${DESK_CRITIC_MODEL:-$DESK_REVIEWER_MODEL}"
    export DESK_CHAIR_MODEL="${DESK_CHAIR_MODEL:-$DESK_REVIEWER_MODEL}"
    export DESK_CHAIR_THINKING_LEVEL="${DESK_CHAIR_THINKING_LEVEL:-HIGH}"
    exec bash scripts/m4-research-desk.sh live
    ;;
  all)
    exec python3 "$kit/start-all.py"
    ;;
  check)
    python3 "$kit/check-services.py"
    bash "$kit/rag-preflight.sh"
    echo 'Ready for the two live proposals. Open http://127.0.0.1:18100/assets/door-check.html in Edge.'
    ;;
  test)
    runner="${DESK_GATEWAY_PYTHON:-var/milestone4/gateway-env/bin/python}"
    if [[ ! -x "$runner" ]]; then
      echo 'Gateway environment missing; start the upstream terminal once to create it.' >&2
      exit 1
    fi
    "$runner" -m unittest discover -s tests/milestone4 -p test_vertex_retry.py -v
    "$runner" -m unittest discover -s tests/milestone4 -p test_front_facade.py -v
    bash scripts/m4-research-desk.sh test
    exec python3 "$kit/check_pair.py" --self-test
    ;;
  grade)
    if [[ ${1:-} == --latest && $# == 2 ]]; then
      latest=$(python3 - "$2" <<'PY'
from pathlib import Path
import sys

directory = Path(sys.argv[1])
files = list(directory.glob("landmarkers-420-browser-*.json"))
if not files:
    sys.exit(f"No saved paired browser results in {directory}. Click Save results JSON first.")
print(max(files, key=lambda path: path.stat().st_mtime_ns))
PY
      )
      set -- "$latest"
    fi
    if [[ $# != 1 ]]; then echo 'Usage: run.sh grade FILE or run.sh grade --latest DOWNLOAD_DIRECTORY' >&2; exit 2; fi
    echo "Reading saved browser run: $1"
    exec python3 "$kit/check_pair.py" --browser-json "$1"
    ;;
  *) echo "Unknown command: $mode" >&2; exit 2 ;;
esac
