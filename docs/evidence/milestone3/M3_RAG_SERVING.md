# RAG serving increment after 17f81be

## Purpose and scope

The published v3 index and its GCS verification remain valid. This increment
makes the HTTP service require that existing index, reports retrieval/generation
failures with non-success HTTP status, and adds an independent manifest-based
consumer restore command. Index preparation remains a separate operation.

The changes are app.py, vector_db.py, a new rag_restore.py, one local HTTP check
script, focused unit tests, and this documentation. The successful response
keeps retrieved_rules, retrieved_permits, report, listen_port, and sender_port;
an index field adds the loaded data version, build ID, collection, and count.

The local check uses the existing rag-index image and user ADC mount. Its
separate temporary HTTP container listens on 127.0.0.1:18001. Normal Compose
serving and the team's eventual cloud runtime identity remain deployment
integration concerns. No service-account key needs to be created for this check.

## What each status establishes

| Status | Evidence |
| --- | --- |
| RESTORED | Manifest and archive generations selected; archive bytes/SHA-256 and extracted metadata/layout checked |
| verified | Existing verifier reopened the consumer database and checked actual counts and query results |
| RAG_INDEX_READY | HTTP service reports the expected index identity and count |
| RAG_SERVING_SMOKE_PASSED | One real HTTP request retrieved rules/permits and returned a nonempty Gemini report |

RESTORED reports expected_counts from the manifest. It does not claim that
Chroma was queried. The following verification command performs that check.
The HTTP smoke check establishes basic service integration, not answer quality,
CatBoost prediction correctness, the orchestrator's /analyze route, or Cloud Run.

## 1. Run focused tests and build the local image

These tests use fake GCS/Chroma/Gemini boundaries, real tar files, and real
loopback HTTP requests. They do not contact cloud services. Run from the
repository root. On a fresh checkout, first follow the existing ADC and
scripts/configure_rag.sh setup in M3_RAG_CLOUD.md.

    ( # Verify the serving changes before using cloud inputs.
      set -euo pipefail # Preserve a failed test or build exit status.
      cd "$HOME/projects/LandmarkersAI-m3-rag-local" # Open the RAG checkout.
      PYTHONPATH=services/rag_service python3 -m unittest discover -s services/rag_service/tests -p 'test_rag_*_increment.py' -v # Run the isolated restore and HTTP behavior tests.
      source var/rag-session.env # Restore the existing Compose mounts and user IDs.
      export RAG_ADC_FILE="$HOME/.config/gcloud/application_default_credentials.json" # Use the Harvard account's existing ADC file.
      export GCP_PROJECT="$RAG_GCP_PROJECT" # Supply the project referenced during Compose parsing.
      docker compose --profile rag-setup build rag-index # Build the changed code with the existing locked environment.
    ) # Keep the tested image available for the next command.

## 2. Restore an independent consumer copy

This downloads the existing approximately 58-MiB snapshot. It uses the manifest
and its exact GCS generation; it does not require the producer's local run files,
change the current symlink, rebuild embeddings, or upload a replacement artifact.

    ( # Restore the published artifact into a new consumer directory.
      set -euo pipefail # Stop if restoration or database verification fails.
      cd "$HOME/projects/LandmarkersAI-m3-rag-local" # Use the existing RAG checkout.
      source var/rag-session.env # Restore runtime mounts and project settings.
      export RAG_ADC_FILE="$HOME/.config/gcloud/application_default_credentials.json" # Use your existing user ADC.
      export GCP_PROJECT="$RAG_GCP_PROJECT" # Supply the Compose project variable.
      RAG_SERVE_ID="serve-$(date -u +%Y%m%d-%H%M%S)" # Create a new consumer directory without reusing any existing index.
      mkdir -p "var/rag-serving/$RAG_SERVE_ID" # Keep operational results outside Git.
      printf 'export RAG_SERVE_ID=%q\n' "$RAG_SERVE_ID" > var/rag-serving.env # Save this consumer ID for subsequent blocks.
      docker compose --profile rag-setup run --rm --no-deps -T rag-index uv run --no-sync python -m src.rag_restore --manifest-uri 'gs://ac215-landmarkersai-data/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json' --manifest-generation 1793761033161723 --output-dir "/work/consumers/$RAG_SERVE_ID" # Download and retain the existing artifact using only its publication identity.
      docker compose --profile rag-setup run --rm --no-deps -T rag-index uv run --no-sync python -m src.rag_index verify --index-dir "/work/consumers/$RAG_SERVE_ID/index" --query 'window repairs' > "var/rag-serving/$RAG_SERVE_ID/index-verification.json" # Reopen and query the independent consumer copy.
      cat "var/rag-serving/$RAG_SERVE_ID/index-verification.json" # Show the actual counts and query IDs.
      printf 'CONSUMER_RESTORE_AND_INDEX_CHECK_PASSED\n' # Print success only after both commands finish.
    ) # Retain the separate consumer copy and its receipt.

Expected measured counts are 1,127 rule chunks, 20,000 permits, and 21,127 total.
The known one-result query IDs are rule_368 and permit_3735. The original
publication and its SHA-256 remain unchanged.

## 3. Exercise the actual RAG HTTP service

The final script invocation below makes ONE real Gemini request in the selected
project. It does not submit training jobs or deploy Cloud Run. Generation access
is separate from GCS access; a 502 can expose a model/permission configuration
problem that the old service hid inside HTTP 200. Use the team's configured
GCP_LOCATION and GENERATIVE_MODEL when they differ from the existing defaults.

    ( # Start an isolated local RAG service and run one real request.
      set -euo pipefail # Stop on startup, identity, retrieval, or generation failure.
      cd "$HOME/projects/LandmarkersAI-m3-rag-local" # Open the RAG checkout.
      source var/rag-session.env # Restore existing ADC/cache mounts and user IDs.
      source var/rag-serving.env # Select the consumer copy created in the previous block.
      export RAG_ADC_FILE="$HOME/.config/gcloud/application_default_credentials.json" # Use the same user ADC as the successful restoration.
      export GCP_PROJECT="$RAG_GCP_PROJECT" # Select the shared project explicitly.
      RAG_SERVE_CONTAINER="liam-rag-$RAG_SERVE_ID" # Name only this temporary local test container.
      RAG_SERVE_RECEIPT="services/rag_service/chroma_db/consumers/$RAG_SERVE_ID/restore-receipt.json" # Locate the new consumer's artifact identity.
      test -s "$RAG_SERVE_RECEIPT" # Require successful independent restoration.
      RAG_SERVE_OPTIONS=( # Configure the temporary HTTP process without editing the team's Compose architecture.
        --no-deps # Start only this one service container.
        -d # Run it in the background while the check sends HTTP requests.
        --name "$RAG_SERVE_CONTAINER" # Keep its logs and cleanup tied to this run.
        -p '127.0.0.1:18001:8001' # Publish the test endpoint only on the laptop's loopback interface.
        -e "CHROMA_PERSIST_DIR=/work/consumers/$RAG_SERVE_ID/index/chroma" # Open the independent GCS-restored database.
        -e 'RAG_REQUIRE_INDEX=1' # Require the selected existing collection.
        -e "GCP_PROJECT=$RAG_GCP_PROJECT" # Use the shared project for the Gemini request.
        -e "GCP_LOCATION=${GCP_LOCATION:-global}" # Preserve the existing generation location unless explicitly configured otherwise.
        -e "GENERATIVE_MODEL=${GENERATIVE_MODEL:-gemini-3.1-flash-lite}" # Preserve the team's current default generation model.
      ) # Finish the temporary service options.
      if docker container inspect "$RAG_SERVE_CONTAINER" >/dev/null 2>&1; then # Preserve an existing container with this name instead of taking ownership of it.
        printf 'STOP: test container already exists: %s. Inspect it before retrying.\n' "$RAG_SERVE_CONTAINER" >&2 # Explain the naming collision.
        exit 1 # Leave the existing container intact.
      fi # Finish checking the temporary container name.
      rag_serving_cleanup() { # Preserve diagnostics and remove only the temporary container started above.
        docker logs "$RAG_SERVE_CONTAINER" > "var/rag-serving/$RAG_SERVE_ID/service.log" 2>&1 || true # Retain startup and request diagnostics locally.
        docker rm -f "$RAG_SERVE_CONTAINER" >/dev/null 2>&1 || true # Release the local port after success or failure.
      } # Finish the cleanup function.
      trap rag_serving_cleanup EXIT # Capture logs and clean up even if Docker fails while starting the container.
      docker compose --profile rag-setup run "${RAG_SERVE_OPTIONS[@]}" rag-index uv run --no-sync python -m src.app # Override the indexing command with the actual HTTP application.
      python3 scripts/check_rag_serving.py --base-url 'http://127.0.0.1:18001' --restore-receipt "$RAG_SERVE_RECEIPT" --output-dir "var/rag-serving/$RAG_SERVE_ID" --generate # Check readiness and make one real RAG request, with no generation retry.
    ) # Keep JSON evidence and diagnostics after the local test container is removed.

A complete success prints RAG_SERVING_SMOKE_PASSED. If it fails, inspect
serving-check.json, response.json if present, and service.log in the displayed
var/rag-serving directory. Preserve the original published index. A missing
permission or unavailable Gemini model is a serving configuration issue, and
should be resolved from the actual error before another model request.

To perform readiness only, omit --generate from the script invocation; the
result is RAG_INDEX_READY and does not establish a generated-answer result.

## 4. Evidence and review

The bundle's collect_serving_evidence.py copies only the successful consumer
receipt, index verification, readiness, request, response, and serving-check
JSON, and writes a scope README. It checks that the current source hashes match
the source recorded by the smoke check. It deliberately excludes service.log,
credentials, the full database, and the archive.

A serving-only change does not rewrite the historical producer manifests or
their implementation hashes. The archive's original producer identity remains
true; the serving-check JSON separately records the consumer code hashes,
checkout commit, and whether its working tree was modified during the test.

The current orchestrator can still wrap a downstream RAG error inside its own
HTTP-200 response. The integration owner should propagate failure or explicitly
mark the response degraded before using /analyze HTTP status as success proof.
This increment's evidence covers the directly tested RAG service.

Confirm the team's receiving branch before opening the feature PR. The earlier
stage2 target in the cloud runbook is historical guidance, not confirmation of
the team's current integration destination.

## File-by-file explanation

| File | Main purpose |
| --- | --- |
| src/vector_db.py | A strict serving call uses get_collection and rejects missing/empty data; normal explicit index builds retain creation behavior |
| src/app.py | Reuses strict loading, measures readiness, stops after retrieval failure, and reports generation failure with HTTP 502 |
| src/rag_restore.py | Reads one manifest generation, verifies its snapshot, and retains a new independent consumer index |
| scripts/check_rag_serving.py | Checks the real local HTTP response and records what actually passed |
| tests/test_rag_serving_increment.py | Exercises application readiness, validation, success, and failure boundaries without cloud services |
| tests/test_rag_restore_increment.py | Exercises archive identity, generation pinning, destination protection, and extraction failure boundaries |

Meaningful Python and shell lines include comments. Long comments can be read
with VS Code word wrap. Generated JSON retains valid JSON syntax; its fields
are explained in the tables and evidence README.
