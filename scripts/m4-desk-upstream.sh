#!/usr/bin/env bash
# Run the two-process launcher with Bash, which supplies traps, background jobs and wait -n.
# Companion to scripts/m4-run-rag-local.sh for the existing Liam M4 branch.
# Treat failed commands, unset variables and pipeline errors as startup failures.
set -euo pipefail
# Locate the checkout and select or provision the Python environment for the HTTP APIs.
# Resolve this script's parent directory to find the repository root.
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# Run imports and file lookups relative to the repository.
cd "$root"
# Choose the requested interpreter or the gateway environment under var/milestone4.
python_bin=${DESK_GATEWAY_PYTHON:-"$root/var/milestone4/gateway-env/bin/python"}
# Build a local environment only if the selected executable is missing.
if [[ ! -x "$python_bin" ]]; then
  # Distinguish a bad explicit interpreter override from a missing default environment.
  if [[ -n ${DESK_GATEWAY_PYTHON:-} ]]; then
    # Report the invalid override to the caller on stderr.
    echo "DESK_GATEWAY_PYTHON must point to an executable gateway interpreter." >&2
    # Exit with a configuration error rather than provisioning a replacement for that override.
    exit 2
  # End handling of the explicit override.
  fi
  # Create the gateway virtual environment using Python 3.12.
  uv venv --python 3.12 var/milestone4/gateway-env
  # Install the orchestrator's declared dependencies into that environment.
  uv pip install --python var/milestone4/gateway-env/bin/python -r services/orchestrator/pyproject.toml
  # Select the interpreter that was just provisioned.
  python_bin="$root/var/milestone4/gateway-env/bin/python"
# End the environment setup.
fi
# Configure the gateway's cloud data and local resolver and retrieval destinations.
# Supply the Google project, allowing an existing choice to take precedence.
export GOOGLE_CLOUD_PROJECT="${GOOGLE_CLOUD_PROJECT:-apcomp-215-508000}"
# Choose the GCS bucket used by the gateway's model/data clients.
export GCS_MODEL_BUCKET="${GCS_MODEL_BUCKET:-landmarkersai}"
# Set the storage prefix for prepared feature data.
export GCS_DATASET_PREFIX="${GCS_DATASET_PREFIX:-datasets/prepared/}"
# Route property resolution to the local resolver process.
export PROPERTY_RESOLVER_URL=http://127.0.0.1:18000/resolve
# Route proposal queries to the local RAG service.
export RAG_SERVICE_URL=http://127.0.0.1:18001/query
# Verify the listening ports before launching the two local server processes.
# Line 1 of 9 below: Execute a small socket probe with the selected gateway interpreter.
# Line 2 of 9 below: Import the TCP socket helper used to probe loopback.
# Line 3 of 9 below: Probe the resolver and orchestrator ports in sequence.
# Line 4 of 9 below: Distinguish a refused connection from an existing listener.
# Line 5 of 9 below: Give each attempted connection half a second to establish.
# Line 6 of 9 below: Abort with a port-specific message when a server already owns the address.
# Line 7 of 9 below: Treat connection refusal as the expected result for a free local port.
# Line 8 of 9 below: Move on to the next port when no process accepts the connection.
# Line 9 of 9 below: End the port-probe program.
"$python_bin" - <<'PY'
import socket
for port in (18000, 18080):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            raise SystemExit(f"Port {port} already has a server. Reuse the running MS4 stack, or stop it before starting this helper.")
    except ConnectionRefusedError:
        continue
PY

# Start both APIs and shut down the other process if one exits or the user interrupts.
# Launch the resolver ASGI app on loopback port 18000 in the background.
"$python_bin" -m uvicorn services.property_resolver.app:app --host 127.0.0.1 --port 18000 &
# Remember the resolver process ID for shutdown and monitoring.
resolver_pid=$!
# Launch the orchestrator ASGI app on loopback port 18080 in the background.
"$python_bin" -m uvicorn services.orchestrator.app:app --host 127.0.0.1 --port 18080 &
# Remember the orchestrator process ID alongside the resolver's.
gateway_pid=$!
# Define the cleanup handler for both processes launched by this script.
cleanup() {
  # Signal both children and tolerate one having already exited.
  kill "$resolver_pid" "$gateway_pid" 2>/dev/null || true
  # Reap both children and tolerate nonzero statuses during shutdown.
  wait "$resolver_pid" "$gateway_pid" 2>/dev/null || true
# Finish defining the cleanup handler.
}
# Run cleanup whenever this launcher exits.
trap cleanup EXIT
# Map a keyboard interrupt to the customary exit code 130.
trap 'exit 130' INT
# Map a termination signal to the customary exit code 143.
trap 'exit 143' TERM
# Wait for the first child to finish so the exit trap can stop its partner.
wait -n "$resolver_pid" "$gateway_pid"
