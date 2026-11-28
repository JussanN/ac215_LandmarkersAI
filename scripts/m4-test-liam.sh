#!/usr/bin/env bash
# Use Bash to run the focused MS4 API and RAG coverage commands.
# Propagate setup, test and report failures through the launcher.
set -euo pipefail

# Resolve the checkout, interpreter and coverage output directory.
# Locate the repository above this script.
repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Change to the root so test discovery and coverage configuration use consistent paths.
cd "$repository_root"

# Use the requested Python interpreter, defaulting to python3.
python_bin="${PYTHON_BIN:-python3}"
# Choose the local output directory for Liam's coverage artifacts.
output_dir="${M4_OUTPUT_DIR:-$repository_root/var/milestone4/liam-tests}"
# Create the output directory and any missing parent directories.
mkdir -p "$output_dir"
# Store its absolute path for subsequent coverage commands.
output_dir="$(cd "$output_dir" && pwd)"

# Add repository modules, the RAG service and its tests to Python's import search path.
export PYTHONPATH="$repository_root:$repository_root/services/rag_service:$repository_root/services/rag_service/tests${PYTHONPATH:+:$PYTHONPATH}"
# Point coverage.py at this run's local measurement data file.
export COVERAGE_FILE="$output_dir/.coverage"

# Measure the gateway tests, then accumulate the focused retrieval regressions.
# Clear previous measurements for this local report using the MS4 coverage configuration.
"$python_bin" -m coverage erase --rcfile=.coveragerc.m4-liam
# Line 1 of 2 below: Start coverage measurement for the milestone test discovery command.
# Line 2 of 2 below: Discover the milestone's test modules and show each case as it runs.
"$python_bin" -m coverage run --rcfile=.coveragerc.m4-liam \
    -m unittest discover -s tests/application -p 'test_*.py' -v

# Re-run the existing focused RAG regressions alongside the new gateway checks.
# Line 1 of 5 below: Append the RAG suite's measurements to the gateway test data.
# Line 2 of 5 below: Invoke the named unittest modules with verbose output.
# Line 3 of 5 below: Exercise retrieval behavior when the classifier result is unavailable.
# Line 4 of 5 below: Exercise the RAG service's incremental serving behavior.
# Line 5 of 5 below: Exercise the service's Chroma HTTP integration.
"$python_bin" -m coverage run --append --rcfile=.coveragerc.m4-liam \
    -m unittest -v \
    test_prediction_unavailable \
    test_rag_serving_increment \
    test_chroma_http_serving

# Export the combined measurements for inspection and CI use.
# Print the per-file coverage table for the configured source set.
"$python_bin" -m coverage report --rcfile=.coveragerc.m4-liam
# Write the coverage data as an XML report.
"$python_bin" -m coverage xml --rcfile=.coveragerc.m4-liam -o "$output_dir/coverage.xml"
# Write the same measurements as a machine-readable JSON report.
"$python_bin" -m coverage json --rcfile=.coveragerc.m4-liam -o "$output_dir/coverage.json"
# Tell the operator where those reports were written.
printf 'Focused API coverage reports saved in %s\n' "$output_dir"
# Clarify the measured service files and the separate team-wide coverage calculation.
printf 'This report measures the orchestrator and RAG app files. The team measures total backend coverage in shared CI.\n'
