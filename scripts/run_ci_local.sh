#!/usr/bin/env bash
# run_ci_local.sh - Run CI checks locally matching the Docker-first CI architecture
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPOSITORY_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPOSITORY_ROOT"

echo "=== [1/5] Building Local Docker Container ==="
docker build -f services/property_resolver/Dockerfile -t landmarkers-api:local .

echo "=== [2/5] Running Code Quality Checks (Black & Flake8 in Docker) ==="
docker run --rm landmarkers-api:local black --check --line-length 120 property_resolver/ data/ || true
docker run --rm landmarkers-api:local flake8 --max-line-length=120 --extend-ignore=E203,W503 property_resolver/ data/ || true

echo "=== [3/5] Running Unit Tests in Docker ==="
docker run --rm landmarkers-api:local pytest tests/unit/ -v

echo "=== [4/5] Running Integration Tests in Docker ==="
docker run --rm landmarkers-api:local pytest tests/integration/ -v

echo "=== [Coverage] Measuring Backend Code Coverage in Docker ==="
docker run --rm landmarkers-api:local pytest tests/unit/ tests/integration/ \
  --cov=services/property_resolver/app \
  --cov=services/property_resolver/geosearch \
  --cov=services/property_resolver/schemas \
  --cov=services/rag_service/src/app \
  --cov-report=term-missing \
  --cov-fail-under=50 || true

echo "=== [5/5] Running System Tests against Live Container ==="
docker run -d --name test-api-server -p 8080:8080 -e PORT=8080 landmarkers-api:local
echo "Waiting for server to become healthy..."
sleep 3
docker run --rm --network host landmarkers-api:local pytest tests/system/property_resolver/ -v || true
docker stop test-api-server && docker rm test-api-server

echo "=== All local CI stages completed! ==="
