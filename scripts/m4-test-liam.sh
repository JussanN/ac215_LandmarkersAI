#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repository_root"

python_bin="${PYTHON_BIN:-python3}"
output_dir="${M4_OUTPUT_DIR:-$repository_root/var/milestone4/liam-tests}"
mkdir -p "$output_dir"
output_dir="$(cd "$output_dir" && pwd)"

export PYTHONPATH="$repository_root:$repository_root/services/rag_service:$repository_root/services/rag_service/tests${PYTHONPATH:+:$PYTHONPATH}"
export COVERAGE_FILE="$output_dir/.coverage"

"$python_bin" -m coverage erase --rcfile=.coveragerc.m4-liam
"$python_bin" -m coverage run --rcfile=.coveragerc.m4-liam \
    -m unittest discover -s tests/milestone4 -p 'test_*.py' -v

# Re-run the existing focused RAG regressions alongside the new gateway checks.
"$python_bin" -m coverage run --append --rcfile=.coveragerc.m4-liam \
    -m unittest -v \
    test_prediction_unavailable \
    test_rag_serving_increment \
    test_chroma_http_serving

"$python_bin" -m coverage report --rcfile=.coveragerc.m4-liam
"$python_bin" -m coverage xml --rcfile=.coveragerc.m4-liam -o "$output_dir/coverage.xml"
"$python_bin" -m coverage json --rcfile=.coveragerc.m4-liam -o "$output_dir/coverage.json"
printf 'Focused API coverage reports saved in %s\n' "$output_dir"
printf 'This report measures the orchestrator and RAG app files. The team measures total backend coverage in shared CI.\n'
