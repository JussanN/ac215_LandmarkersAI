#!/usr/bin/env bash
# Run from any checkout directory with the coverage requirements installed.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=var/ms5/coverage
mkdir -p "$out"
export COVERAGE_RCFILE="$PWD/.coveragerc.ms5"
export COVERAGE_FILE="$PWD/$out/.coverage"
export PYTHONPATH="$PWD:$PWD/services/rag_service"
export WANDB_MODE=offline
unset CLASSIFIER_URL LANDMARKERS_CLASSIFIER_SCHEMA PROPERTY_RESOLVER_URL RAG_SERVICE_URL
unset GCS_MODEL_BUCKET CHROMA_SERVER_HOST CHROMA_REQUIRE_HTTP CHROMA_INDEX_MANIFEST PREPARED_BUILDINGS_GENERATION
python -m coverage erase
python -m coverage run -m pytest -q --import-mode=importlib --junitxml="$out/tests.xml" \
  tests/property_resolver/{unit,integration} services/property_resolver/tests \
  tests/orchestrator/{unit,integration} tests/application \
  tests/rag_service/{unit,integration} services/research_desk/tests \
  tests/model-deploy/unit/test_model_server.py tests/model-deploy/integration \
  modeling/tests/test_pathway_model.py data/preparation/tests/test_csv_io.py \
  tests/ms5_unit
python -m coverage json -o "$out/coverage.json"
python -m coverage xml -o "$out/coverage.xml"
# Evaluate the exact line fraction (before display rounding) in addition to
# coverage.py's human-readable report.
python scripts/ms5_coverage/gaps.py "$out/coverage.json" > "$out/gaps.md"
python -m coverage report --fail-under=70 | tee "$out/coverage.txt"
python - "$out/coverage.json" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as source:
    total = json.load(source)["totals"]
if 100 * total["covered_lines"] < 70 * total["num_statements"]:
    raise SystemExit("Fewer than 70% of executable backend lines were covered")
PY
