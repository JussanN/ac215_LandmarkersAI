#!/usr/bin/env bash
# Use Bash for the argument arrays and strict handling in this developer launcher.
# Run the Desk from the repository root so service imports work from any calling directory.
# Propagate failures from setup commands, unset values and pipelines.
set -euo pipefail
# Find the checkout and validate the local developer action.
# Locate the repository above this script so it can be called from another directory.
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# Set the repository as the working directory for Python module discovery.
cd "$root"
# Default to the saved demo when the caller supplies no action.
action=${1:-demo}
# Match the requested Research Desk operation.
case "$action" in
  # Accept demo, live or test as the supported actions.
  demo|live|test) ;;
  # Show the allowable actions on stderr and return an argument error for every other value.
  *) echo "Usage: bash scripts/m4-research-desk.sh [demo|live|test]" >&2; exit 2 ;;
# End action validation.
esac

# Build the Python command from either a prepared interpreter or the service's uv lock.
# Detect an explicit interpreter override supplied by the developer.
if [[ -n ${DESK_PYTHON:-} ]]; then
  # Keep the interpreter path as a single argument, including any spaces.
  runner=("$DESK_PYTHON")
# Use the default locked uv workflow when no override was supplied.
else
  # Point uv at the Desk project and require its committed lock and Python 3.12.
  runner=(uv run --locked --project services/research_desk --python 3.12)
  # Check whether this run needs the live provider SDK.
  if [[ $action == live || $action == test ]]; then
    # Install the live extra for service requests and adapter tests.
    runner+=(--extra live)
  # Finish selecting the optional provider dependencies.
  fi
  # Ask uv to run Python inside the selected environment.
  runner+=(python)
# Finish constructing the interpreter command.
fi

# Run the isolated test suite or serve the configured browser UI with one result store.
# Select the test path before starting any web service.
if [[ $action == test ]]; then
  # Use demo settings for the unit-test process.
  export DESK_MODE=demo
  # Discover the Desk tests, print individual outcomes and return their actual exit status.
  exec "${runner[@]}" -m unittest discover -s services/research_desk/tests -p 'test_*.py' -v
# Finish handling the test action.
fi
# Let the app choose live or demo behavior from the validated action.
export DESK_MODE="$action"
# Supply an orchestrator destination when running against live services.
if [[ $action == live ]]; then
  # Preserve any explicit analysis URL or select the host's local orchestrator.
  export DESK_ANALYZE_URL="${DESK_ANALYZE_URL:-http://127.0.0.1:18080/analyze}"
  # Echo the destination so the operator can verify where proposals will be sent.
  echo "Research Desk will send proposals to $DESK_ANALYZE_URL"
# Finish live-only configuration.
fi
# Select the developer UI port, defaulting to 18100.
port=${DESK_PORT:-18100}
# Print the local browser URL and the shutdown shortcut.
echo "Open http://127.0.0.1:$port/ ($action). Ctrl+C stops this web service."
# Serve the Desk module on loopback with one worker sharing its in-memory analyses.
exec "${runner[@]}" -m uvicorn services.research_desk.app:app --host 127.0.0.1 --port "$port" --workers 1
