#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export MS5_FIXTURE_IMAGE="landmarkers-pr-backend:$$"
stack=(docker compose -p "landmarkers-pr-$$" -f tests/ms5_integration/compose.yml)
cleanup() {
    local status=$?
    if (( status != 0 )); then "${stack[@]}" logs --no-color --tail=100 >&2 || true; fi
    "${stack[@]}" down --remove-orphans --rmi local >/dev/null || true
    docker image rm "$MS5_FIXTURE_IMAGE" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker build -f services/orchestrator/Dockerfile -t "$MS5_FIXTURE_IMAGE" .
"${stack[@]}" up --build --detach
url="http://$("${stack[@]}" port research-desk 18100)"
for backend in 'orchestrator 8080 /health' 'resolver 8000 /health' 'classifier 8081 /health' 'rag 8001 /health' 'research-desk 18100 /api/config'; do
    read -r service port path <<< "$backend"
    # A healthy Desk alone tells us nothing about asynchronous downstream startup.
    ready=false
    for _ in {1..60}; do
        if "${stack[@]}" exec -T "$service" python -c \
            "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$port$path', timeout=2).close()" \
            >/dev/null 2>&1; then ready=true; break; fi
        sleep 1
    done
    if [[ "$ready" != true ]]; then echo "$service did not start" >&2; exit 1; fi
done
python3 scripts/ms5_integration/check.py --url "$url" --fixture
