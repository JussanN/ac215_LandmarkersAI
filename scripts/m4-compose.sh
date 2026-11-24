#!/usr/bin/env bash
# Select Bash using the caller's PATH so arrays, case patterns and parameter expansion work.
# From any directory, start the local Research Desk stack defined in the root Compose file.
# Exit on a failed command or unset variable and propagate errors within pipelines.
set -euo pipefail

# Print the available lifecycle commands without starting Docker or contacting Google.
# Define the help printer used for both explicit help and rejected arguments.
usage() {
    # Line 1 of 10 below: Feed the literal usage guide to cat so punctuation in the examples prints unchanged.
    # Line 2 of 10 below: Introduce the launcher syntax and the optional detached flag.
    # Line 3 of 10 below: Describe the default build-and-serve action.
    # Line 4 of 10 below: Describe the form of startup that waits for readiness and returns to the shell.
    # Line 5 of 10 below: Advertise the local checks that run without a new live proposal.
    # Line 6 of 10 below: Identify the command that lists this project's containers.
    # Line 7 of 10 below: Explain how to leave the log viewer.
    # Line 8 of 10 below: Describe shutdown while preserving named volumes.
    # Line 9 of 10 below: Identify the command that lists configured service names.
    # Line 10 of 10 below: Close the usage text sent to standard output.
    cat <<'HELP'
Usage: bash scripts/m4-compose.sh [up [-d]|check|status|logs|down|config|help]
  up       Validate the serving schema, build the images and start the live stack (default).
  up -d    Start in the background and wait for the services to become healthy.
  check    Check the four services, UI and local retrieval without submitting a proposal.
  status   List containers for this Compose project.
  logs     Follow this project's logs. Ctrl+C ends log viewing.
  down     Stop and remove this project's containers, keeping its volumes.
  config   List the services in the default Compose configuration.
HELP
# End the help function so option parsing can continue below.
}

# Interpret and validate the subcommand before doing any setup.
# Use the first argument as the requested operation, defaulting to startup.
action=${1:-up}
# Consume that operation so only its options remain in the positional arguments.
if (( $# > 0 )); then shift; fi
# Print help and exit successfully for any of the supported help spellings.
if [[ $action == --help || $action == -h || $action == help ]]; then usage; exit 0; fi
# Choose the argument-validation rules for this operation.
case $action in
    # Enter the validation branch for bringing up the service stack.
    up)
        # Accept zero options or one -d flag and report a usage error for other inputs.
        if (( $# > 1 )) || { (( $# == 1 )) && [[ $1 != -d ]]; }; then usage >&2; exit 2; fi
        # Complete validation for up.
        ;;
    # Group commands that accept no trailing options.
    check|status|logs|down|config)
        # Print usage to stderr and exit with code 2 if one of those commands received an argument.
        if (( $# != 0 )); then usage >&2; exit 2; fi
        # Finish the no-options branch.
        ;;
    # Reject an unknown operation with usage information and exit code 2.
    *) usage >&2; exit 2 ;;
# Finish validating the command line.
esac

# Select the Application Default Credentials file.
if [[ -n "${LANDMARKERS_ADC_FILE:-}" ]]; then
    # Use an explicitly provided path.
    adc="$LANDMARKERS_ADC_FILE"

elif [[ -n "${M4_ADC_FILE:-}" ]]; then
    # Support the older project-specific override.
    adc="$M4_ADC_FILE"

elif [[ -n "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]]; then
    # Support the standard Google credentials override.
    adc="$GOOGLE_APPLICATION_CREDENTIALS"

elif [[ "$(uname -s)" == MINGW* ||
        "$(uname -s)" == MSYS* ||
        "$(uname -s)" == CYGWIN* ]]; then
    # Locate the ADC file used by Google Cloud SDK on Windows Git Bash.
    gcloud_config_dir="$(gcloud info --format='value(config.paths.global_config_dir)')"
    adc="$(cygpath -u "$gcloud_config_dir")/application_default_credentials.json"

else
    # Use the standard ADC path on Linux and macOS.
    adc="${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}/application_default_credentials.json"
fi

# Convert a relative path to an absolute path.
if [[ "$adc" != /* ]]; then
    adc="$PWD/$adc"
fi

# Export the path so Docker Compose can mount it into the containers.
export LANDMARKERS_ADC_FILE="$adc"

# Stop if the credential file is missing or unreadable.
if [[ ! -f "$LANDMARKERS_ADC_FILE" ||
      ! -r "$LANDMARKERS_ADC_FILE" ]]; then
    echo "ADC file was not found or is not readable:" >&2
    echo "$LANDMARKERS_ADC_FILE" >&2
    echo "Run: gcloud auth application-default login" >&2
    exit 1
fi

# Read the host user's numeric ID for the container user setting.
LANDMARKERS_UID=$(id -u)
# Read the host user's primary group ID for the corresponding group setting.
LANDMARKERS_GID=$(id -g)
# Make both numeric IDs available to Docker Compose.
export LANDMARKERS_UID LANDMARKERS_GID

# Point every lifecycle command at the same Compose project and repository.
# Find the repository one directory above this launcher, independent of where the caller ran it.
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
# Run subsequent project commands from that directory.
cd -- "$root"
# This launcher starts the application. Separate data jobs use explicit Compose profiles.
# Clear inherited default profiles so optional data jobs stay opt-in.
export COMPOSE_PROFILES=
# Keep the project name and absolute Compose path together as separate command arguments.
compose=(docker compose -p landmarkers-ms4 -f "$root/docker-compose.yml")

# Start, inspect or stop the local stack according to the previously validated action.
# Dispatch the operation to its implementation.
case $action in
    # Prepare the four live application containers.
    up)
        # Check that the ADC mount source exists as a readable file.
        if [[ ! -f $adc || ! -r $adc ]]; then
            # Tell the operator where to select or create the missing local credential.
            echo 'Select a readable ADC file with LANDMARKERS_ADC_FILE, or run gcloud auth application-default login in this shell.' >&2
            # Abort startup before trying to mount an unusable credential.
            exit 1
        # Finish the credential readability check.
        fi
        # Refresh the classifier schema from the registered deployment before building the stack.
        python3 scripts/ms4-desk/classifier_schema.py --refresh
        # Tell the operator where the UI listens and how to perform the follow-up checks.
        echo 'Open http://127.0.0.1:18100 when the services are ready. Run this script with check from a second terminal.'
        # Test whether the caller requested detached startup.
        if [[ ${1:-} == -d ]]; then
            # Replace the shell with Compose and wait for healthy services in the background.
            exec "${compose[@]}" up --build --wait
        # Finish handling detached startup.
        fi
        # In foreground mode, replace the shell with Compose so logs and signals go directly to it.
        exec "${compose[@]}" up --build
        # End the startup branch.
        ;;
    # List this project's running and stopped containers.
    status) exec "${compose[@]}" ps -a ;;
    # Stream logs from this project's services until the caller stops following.
    logs)   exec "${compose[@]}" logs --follow ;;
    # Remove this project's containers and network while retaining its named volumes.
    down)   exec "${compose[@]}" down ;;
    # Print the service names selected by the default Compose configuration.
    config) exec "${compose[@]}" config --services ;;
    # Check the running processes, then prove the current index can answer a retrieval-only request.
    # Enter the diagnostic branch of the launcher.
    check)
        # Capture the service names whose containers Compose currently reports as running.
        running=$("${compose[@]}" ps --services --status running)
        # Test each of the four services needed by the live UI.
        for service in research-desk orchestrator property_resolver rag_service; do
            # Compare each name as an exact line against the running-services list.
            if ! grep -Fxq "$service" <<<"$running"; then
                # Identify the missing service and direct the operator to the stack's logs.
                echo "Compose service $service is not running yet. See bash scripts/m4-compose.sh logs." >&2
                # Stop checking as soon as a required service is missing.
                exit 1
            # Finish the check for this service name.
            fi
        # Finish checking all four containers.
        done
        # Verify the service health, Desk configuration and browser-facing example routes.
        python3 scripts/ms4-desk/check-services.py
        # Line 1 of 27 below: Run a short Python retrieval probe from standard input.
        # Line 2 of 27 below: Load the JSON decoder for the health response and encoder for the POST body.
        # Line 3 of 27 below: Load the process exit helper for a readable failure message.
        # Line 4 of 27 below: Import the HTTP client exception used when contacting the local RAG service.
        # Line 5 of 27 below: Import the proxy, request and opener helpers used for loopback HTTP.
        # Line 7 of 27 below: Select the published local RAG port used by this Compose file.
        # Line 8 of 27 below: Send requests directly to loopback, ignoring any system proxy settings.
        # Line 9 of 27 below: Convert transport and response-validation errors into a single operator-facing failure.
        # Line 10 of 27 below: Read the RAG health response with a ten-second deadline.
        # Line 11 of 27 below: Decode the health body to inspect the restored index information.
        # Line 12 of 27 below: Require a healthy response and embedded Chroma mode.
        # Line 13 of 27 below: Also require an index build ID and a nonzero record count.
        # Line 14 of 27 below: Reject an empty or incorrectly configured index before retrieval.
        # Line 15 of 27 below: Report the restored build and number of records and flush the status before querying.
        # Line 16 of 27 below: Use the full sample door proposal as the retrieval text.
        # Line 17 of 27 below: Encode the JSON body and target the RAG service's retrieval-only route.
        # Line 18 of 27 below: Identify the request body as JSON.
        # Line 19 of 27 below: Allow up to two minutes for the first embedding lookup and retrieval.
        # Line 20 of 27 below: Decode the returned retrieval result into a mapping.
        # Line 21 of 27 below: Read the per-type match groups, falling back to an empty mapping.
        # Line 22 of 27 below: Require both rule and permit hits and an explicit indication that generation was skipped.
        # Line 23 of 27 below: Report a failed retrieval contract if any of those conditions are missing.
        # Line 24 of 27 below: Print separate counts of retrieved rules and permits.
        # Line 25 of 27 below: Catch connection failures and invalid response data from this check.
        # Line 26 of 27 below: Exit with a diagnostic that points to the Compose logs.
        # Line 27 of 27 below: End the literal Python program before returning to shell dispatch.
        python3 - <<'PY'
import json
import sys
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

base = "http://127.0.0.1:18001"
http = build_opener(ProxyHandler({}))
try:
    with http.open(base + "/health", timeout=10) as response:
        health = json.load(response)
    if (health.get("status") != "ok" or health.get("connection_mode") != "embedded"
            or not health.get("index_build_id") or not health.get("count")):
        raise ValueError("RAG did not report a ready local index")
    print(f"Ready: {health['index_build_id']} ({health['count']} indexed records).", flush=True)
    payload = {"query": "Replace the historic main entrance door on the front facade."}
    request = Request(base + "/retrieve", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with http.open(request, timeout=120) as response:
        result = json.load(response)
    matches = result.get("matches", {})
    if not (matches.get("rule") and matches.get("permit") and result.get("generation_performed") is False):
        raise ValueError("expected local rule and permit matches from the retrieval-only API")
    print(f"Local retrieval passed: {len(matches['rule'])} rule and {len(matches['permit'])} permit match(es).")
except (OSError, URLError, ValueError) as exc:
    sys.exit(f"RAG check failed: {exc}. Inspect bash scripts/m4-compose.sh logs.")
PY
        # Finish the diagnostic branch.
        ;;
# End the dispatch table.
esac
