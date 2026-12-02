#!/usr/bin/env bash
# Run the host-side upstream preparation with Bash.
# Run from the team's MS4 checkout. Ctrl+C stops both local API processes.
# Make the launch stop if a prerequisite check or schema refresh fails.
set -euo pipefail
# Resolve the checkout and confirm that it includes the facade-aware orchestrator.
# Find the directory containing the matching schema verification program.
kit=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# Find the current checkout's top-level directory.
root=$(git rev-parse --show-toplevel)
# Make that root the starting point for launcher and app paths.
cd "$root"
# Check that the upstream runner and orchestrator implementation both exist.
if [[ ! -f scripts/m4-desk-upstream.sh || ! -f services/orchestrator/app.py ]]; then
  # Identify a checkout that lacks one of these required files.
  echo "Start from the LandmarkersAI MS4 Research Desk checkout." >&2
  # Return a configuration error before cloud access or service startup.
  exit 2
# Finish the required-file checks.
fi
# Look for the orchestrator's switch for opting into a verified classifier schema.
if ! grep -q 'LANDMARKERS_CLASSIFIER_SCHEMA' services/orchestrator/app.py; then
  # Explain that this version of the gateway lacks the expected adapter.
  echo "This checkout lacks the front-facade classifier adapter." >&2
  # Exit before starting the incompatible upstream service.
  exit 2
# End the adapter check.
fi
# Verify the schema, link it to the orchestrator and launch the local HTTP processes.
# Run schema verification and forward any caller-supplied refresh options.
python3 "$kit/classifier_schema.py" "$@"
# Tell the orchestrator where to load the locally verified schema.
export LANDMARKERS_CLASSIFIER_SCHEMA="$root/var/milestone4/420-verified-schema.json"
# Build the direct-loopback list while retaining both variants of existing proxy exclusions.
local_bypass="127.0.0.1,localhost,${no_proxy:-},${NO_PROXY:-}"
# Export the combined exclusions for HTTP clients using either environment spelling.
export NO_PROXY="$local_bypass" no_proxy="$local_bypass"
# Replace the wrapper with the resolver and orchestrator launcher.
exec bash scripts/m4-desk-upstream.sh
