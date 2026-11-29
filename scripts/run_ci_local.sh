#!/usr/bin/env bash
# Run LandmarkersAI local CI checks using service-specific uv environments.
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$SCRIPT_DIR/.."

FAILED=0
RESULTS=()
API_PID=""
ORCHESTRATOR_PID=""

cleanup() {
    for pid in "$API_PID" "$ORCHESTRATOR_PID"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

run_check() {
    local name="$1"
    shift
    printf '\n>>> %s\n' "$name"
    if "$@"; then
        RESULTS+=("PASS | $name")
    else
        RESULTS+=("FAIL | $name")
        FAILED=1
    fi
}

# Verify the FastAPI application identity using its OpenAPI title.
service_matches() {
    local port="$1" expected="$2" project="$3"
    uv run --project "$project" python -c '
import json, sys, urllib.request
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/openapi.json", timeout=2) as r:
        title = json.load(r)["info"]["title"]
    normalize = lambda s: "".join(c for c in s.lower() if c.isalnum())
    sys.exit(0 if normalize(sys.argv[2]) in normalize(title) else 1)
except Exception:
    sys.exit(1)
' "$port" "$expected"
}

port_available() {
    uv run --project "$1" python -c '
import socket, sys
with socket.socket() as s:
    try:
        s.bind(("127.0.0.1", int(sys.argv[1])))
    except OSError:
        sys.exit(1)
' "$2"
}

wait_for_health() {
    local port="$1" pid="$2" expected="$3" project="$4"
    for ((attempt=1; attempt<=60; attempt++)); do
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "Server exited before becoming healthy."
            return 1
        fi
        if curl -fsS --max-time 2 "http://127.0.0.1:$port/health" >/dev/null 2>&1; then
            service_matches "$port" "$expected" "$project" || return 1
            return 0
        fi
        sleep 2
    done
    echo "Service failed to become healthy on port $port."
    return 1
}

system_tests() {
    local service="$1" port="$2" expected="$3" url_var="$4"
    local project="services/$service" pid
    # Do not silently reuse an existing server: it may contain stale code.
    if ! port_available "$project" "$port"; then
        echo "Port $port is occupied or unavailable. Stop the existing service and retry."
        return 1
    fi
    echo "Starting $service on port $port..."
    uv run --project "$project" python -m uvicorn \
        "services.$service.app:app" --app-dir . --host 127.0.0.1 --port "$port" &
    pid=$!
    if [[ "$service" == property_resolver ]]; then
        API_PID="$pid"
    else
        ORCHESTRATOR_PID="$pid"
    fi
    wait_for_health "$port" "$pid" "$expected" "$project" || return 1
    env "$url_var=http://127.0.0.1:$port" \
        uv run --project "$project" python -m pytest \
        "tests/$service/system/" -v --tb=short
}

echo '=== [1/5] Code Quality Checks ==='
run_check 'Python linting and formatting' uvx pre-commit run --all-files
run_check 'Frontend ESLint' npx --yes eslint@8 services/ui/app.js --config services/ui/.eslintrc.json

echo '=== [2/5] Property Resolver Tests ==='
run_check 'Property Resolver - Unit, Integration and Coverage' \
    uv run --project services/property_resolver python -m pytest \
    tests/property_resolver/unit/ tests/property_resolver/integration/ \
    -v --tb=short --cov=services.property_resolver \
    --cov-report=term-missing --cov-fail-under=50
run_check 'Property Resolver - System Tests' \
    system_tests property_resolver 8080 'Property Resolver' PROPERTY_RESOLVER_BASE_URL

echo '=== [3/5] Orchestrator Tests ==='
run_check 'Orchestrator - Unit, Integration and Coverage' \
    uv run --project services/orchestrator python -m pytest \
    tests/orchestrator/unit/ tests/orchestrator/integration/ \
    -v --tb=short --cov=services.orchestrator \
    --cov-report=term-missing --cov-fail-under=50
run_check 'Orchestrator - System Tests' \
    system_tests orchestrator 8002 'Orchestrator' ORCHESTRATOR_BASE_URL

echo '=== [4/5] RAG Service Tests ==='
run_check 'RAG Service - Unit, Integration and Coverage' \
    uv run --project services/rag_service python -m pytest \
    tests/rag_service/unit/ tests/rag_service/integration/ \
    -v --tb=short --cov=src.app --cov=src.agent \
    --cov=src.vector_db --cov=src.config \
    --cov-report=term-missing --cov-fail-under=50
run_check 'RAG Service - System Tests' \
    uv run --project services/rag_service python -m pytest \
    tests/rag_service/system/ -v --tb=short

echo '=== [5/5] Local CI Test Summary ==='
printf '%-60s %s\n' 'CHECK' 'STATUS'
for result in "${RESULTS[@]}"; do
    printf '%-60s %s\n' "${result#* | }" "${result%% | *}"
done
if [[ "$FAILED" -ne 0 ]]; then
    echo '=== Local CI pipeline FAILED ==='
    exit 1
fi
echo '=== All local CI checks PASSED ==='
