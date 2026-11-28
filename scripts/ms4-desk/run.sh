#!/usr/bin/env bash
# Select Bash for subcommand dispatch, argument processing and foreground execution.
# Run from the user's existing MS4 working tree. All service processes stay in the foreground.
# Fail on setup errors, unbound variables and errors within pipelines.
set -euo pipefail
# Locate the helper scripts and validate the requested checkout.
# Capture the helper directory before changing to the repository root.
kit=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# Select the requested subcommand, defaulting to help.
mode=${1:-help}
# Remove the subcommand from the remaining positional arguments.
if (( $# > 0 )); then shift; fi
# Handle help before requiring a Git checkout.
if [[ $mode == help ]]; then
  # List the launcher commands and the optional arguments position.
  echo 'Usage: bash scripts/ms4-desk/run.sh {rag|upstream|desk|all|check|test|grade} [arguments]'
  # Return success after displaying usage.
  exit 0
# Finish handling the help request.
fi
# Move to the current checkout's top-level directory.
cd "$(git rev-parse --show-toplevel)"
# Check for the Desk gateway and standalone RAG launcher to identify the MS4 checkout.
if [[ ! -f services/research_desk/app.py || ! -f scripts/m4-run-rag-local.sh ]]; then
  # Explain the required working tree if either file is missing.
  echo 'Run inside the LandmarkersAI MS4 Research Desk checkout.' >&2
  # Exit with a usage or checkout error.
  exit 2
# End the checkout guard.
fi
# Configure shared local addresses and cloud credentials for the legacy foreground helpers.
# Add both loopback names to the uppercase proxy exclusion list.
export NO_PROXY="localhost,127.0.0.1,${NO_PROXY:-}"
# Do the same for clients reading the lowercase exclusion list.
export no_proxy="localhost,127.0.0.1,${no_proxy:-}"
# Select the team's Google project for this workflow.
export GOOGLE_CLOUD_PROJECT=apcomp-215-508000
# Select the RAG ADC override, Google application credential path or gcloud default.
export M4_ADC_FILE="${M4_ADC_FILE:-${GOOGLE_APPLICATION_CREDENTIALS:-$HOME/.config/gcloud/application_default_credentials.json}}"
# Make the selected credential visible to Google client libraries.
export GOOGLE_APPLICATION_CREDENTIALS="$M4_ADC_FILE"
# Publish the standalone RAG service on the expected loopback port.
export M4_RAG_PORT=18001
# Set the Research Desk's browser port for these helpers.
export DESK_PORT=18100
# Dispatch to a single service, the supervised stack, readiness checks or the saved-case grader.
# Match the requested MS4 helper command.
case $mode in
  # Select standalone RAG startup.
  rag)
    # Announce a time-limited Docker health check.
    echo 'Checking Docker in WSL (10 seconds)...'
    # Allow ten seconds for Docker to list containers and a short grace period for termination.
    if ! timeout -k 2s 10s docker ps >/dev/null; then
      # Give WSL and Docker Desktop recovery guidance if the daemon fails to answer.
      echo 'Docker did not answer. Start Docker Desktop; verify Linux containers / WSL integration before starting RAG.' >&2
      # Stop RAG startup on the failed Docker check.
      exit 1
    # End the Docker probe.
    fi
    # Test that the host ADC file can be read.
    if ! test -r "$M4_ADC_FILE"; then
      # Describe how to obtain credentials or select an existing ADC file.
      echo 'The local ADC file is missing. In WSL, run gcloud auth application-default login or select the existing ADC file with M4_ADC_FILE.' >&2
      # Abort the launch before mounting a missing credential.
      exit 1
    # End the credential readability check.
    fi
    # Hand foreground control to the standalone RAG build-and-serve script.
    exec bash scripts/m4-run-rag-local.sh
    # End the RAG branch.
    ;;
  # Select the resolver and orchestrator helper.
  upstream)
    # Forward the remaining options to the upstream schema and startup script.
    exec bash "$kit/start-upstream.sh" "$@"
    # End the upstream branch.
    ;;
  # Select the host-run live Research Desk.
  desk)
    # Check for the browser page used by the paired door test.
    if [[ ! -f services/research_desk/ui/door-check.html ]]; then
      # Identify the missing page before starting the UI.
      echo 'The paired test page is missing from this checkout.' >&2
      # Exit when the checkout lacks the expected testing asset.
      exit 1
    # End the browser asset check.
    fi
    # Give the Desk provider client the same project as the rest of the stack.
    export DESK_PROJECT="$GOOGLE_CLOUD_PROJECT"
    # Route proposal submissions to the host's orchestrator endpoint.
    export DESK_ANALYZE_URL=http://127.0.0.1:18080/analyze
    # Select the global location for the chat provider.
    export DESK_LOCATION=global
    # Provide the analyst model default while retaining an explicit override.
    export DESK_ANALYST_MODEL="${DESK_ANALYST_MODEL:-gemini-3.1-flash-lite}"
    # Select the default prediction-reviewer model.
    export DESK_REVIEWER_MODEL="${DESK_REVIEWER_MODEL:-gemini-3.5-flash}"
    # Default the critic to the selected reviewer model.
    export DESK_CRITIC_MODEL="${DESK_CRITIC_MODEL:-$DESK_REVIEWER_MODEL}"
    # Default the council chair to that same reviewer model unless overridden.
    export DESK_CHAIR_MODEL="${DESK_CHAIR_MODEL:-$DESK_REVIEWER_MODEL}"
    # Request the configured chair thinking level, with HIGH as the default.
    export DESK_CHAIR_THINKING_LEVEL="${DESK_CHAIR_THINKING_LEVEL:-HIGH}"
    # Replace the wrapper with the live Desk developer launcher.
    exec bash scripts/m4-research-desk.sh live
    # End the Desk branch.
    ;;
  # Select the supervisor that starts the legacy service processes together.
  all)
    # Replace this process with the Python stack supervisor.
    exec python3 "$kit/start-all.py"
    # End the supervised-start branch.
    ;;
  # Select the service-readiness checks.
  check)
    # Check the local endpoints and browser assets served by the stack.
    python3 "$kit/check-services.py"
    # Verify RAG credentials and exercise a retrieval-only query.
    bash "$kit/rag-preflight.sh"
    # Print the browser test URL after the checks succeed.
    echo 'Ready for the two live proposals. Open http://127.0.0.1:18100/assets/door-check.html in Edge.'
    # End the readiness branch.
    ;;
  # Select the focused offline regressions.
  test)
    # Choose the prepared Python interpreter for the gateway tests.
    runner="${DESK_GATEWAY_PYTHON:-var/milestone4/gateway-env/bin/python}"
    # Check whether that interpreter can be executed.
    if [[ ! -x "$runner" ]]; then
      # Explain how to provision the gateway environment before rerunning these tests.
      echo 'Gateway environment missing; start the upstream terminal once to create it.' >&2
      # Stop when the configured interpreter is unavailable.
      exit 1
    # End the interpreter check.
    fi
    # Discover tests for the classifier's response to transient and persistent Vertex errors.
    "$runner" -m unittest discover -s tests/application -p test_vertex_retry.py -v
    # Discover tests for the front-facade classifier schema handling.
    "$runner" -m unittest discover -s tests/application -p test_front_facade.py -v
    # Run the Research Desk gateway and chat test suite.
    bash scripts/m4-research-desk.sh test
    # Finish by executing the paired-result grader's built-in tests.
    exec python3 "$kit/check_pair.py" --self-test
    # End the regression-test branch.
    ;;
  # Select grading of saved browser results.
  grade)
    # Recognize the two-argument form that selects the newest browser export.
    if [[ ${1:-} == --latest && $# == 2 ]]; then
      # Line 1 of 11 below: Run a Python filename lookup and capture the selected path for the shell.
      # Line 2 of 11 below: Import filesystem path operations for locating candidate exports.
      # Line 3 of 11 below: Import command-line arguments and error reporting.
      # Line 5 of 11 below: Read the download directory supplied after --latest.
      # Line 6 of 11 below: Collect the paired-test browser JSON exports in that directory.
      # Line 7 of 11 below: Check whether any eligible export exists.
      # Line 8 of 11 below: Tell the operator to save the browser results if the directory contains no match.
      # Line 9 of 11 below: Print the filename with the most recent modification timestamp.
      # Line 10 of 11 below: End the literal filename-selection script.
      # Line 11 of 11 below: Finish command substitution and assign the resulting filename to latest.
      latest=$(python3 - "$2" <<'PY'
from pathlib import Path
import sys

directory = Path(sys.argv[1])
files = list(directory.glob("landmarkers-420-browser-*.json"))
if not files:
    sys.exit(f"No saved paired browser results in {directory}. Click Save results JSON first.")
print(max(files, key=lambda path: path.stat().st_mtime_ns))
PY
      )
      # Replace the --latest arguments with the selected filename.
      set -- "$latest"
    # Finish selecting an export automatically.
    fi
    # Require exactly one file after expansion, or explain the supported forms.
    if [[ $# != 1 ]]; then echo 'Usage: run.sh grade FILE or run.sh grade --latest DOWNLOAD_DIRECTORY' >&2; exit 2; fi
    # Identify the saved JSON export that will be graded.
    echo "Reading saved browser run: $1"
    # Execute the grader against that export without rerunning live proposals.
    exec python3 "$kit/check_pair.py" --browser-json "$1"
    # End the grading branch.
    ;;
  # Report any unsupported command and return an argument error.
  *) echo "Unknown command: $mode" >&2; exit 2 ;;
# End launcher dispatch.
esac
