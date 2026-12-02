# Earlier RAG and Chroma sources

These historical files have exact-byte checks. Their original line numbers and comments still apply. The shell table explains the production entrypoint. The Chroma sections identify each helper and the purpose of any code lines without inline comments.

## Cloud Run startup

`services/rag_service/start-cloud-run.sh` is also used to restore the pinned Chroma snapshot before local startup. The M3 candidate check compares the wrapper’s SHA-256 before proceeding.

| Line | What it does |
| ---: | --- |
| 1 | Use POSIX sh for the entrypoint declared by the image or deployment. |
| 2 | Explain how Cloud Run selects this wrapper. |
| 3 | Exit after a failed command or use of an unset variable. |
| 5 | Require the project ID used for cloud access and generation. |
| 6 | Require a specific manifest object so the restore selects an index. |
| 7 | Require the exact object generation so a newer upload under the same name cannot silently change the index. |
| 9 | Detect HTTP Chroma settings that conflict with this entrypoint’s embedded database. |
| 10 | Write the configuration error to stderr so it appears in service logs. |
| 11 | End startup with a nonzero status before touching the index. |
| 12 | Close the incompatible-configuration check. |
| 14 | Introduce the isolated restore step and its verification. |
| 15 | Create a unique writable directory in the container’s temporary filesystem. |
| 16 | Request cleanup of this run’s directory when the shell exits; the final exec replaces the shell on successful startup. |
| 17 | Reserve a fresh subdirectory for the restored index and metadata. |
| 18 | Run the restore module using the dependencies already installed by uv. |
| 19 | Pass the selected manifest URI as the source of the restore. |
| 20 | Pin the manifest object to the requested generation. |
| 21 | Tell the GCS client which project to use. |
| 22 | Place the restored snapshot under the fresh run-specific directory. |
| 24 | Apply the restored paths before importing the serving module. |
| 25 | Make the embedded Chroma client open the newly restored index. |
| 26 | Point the service’s index checks at the accompanying manifest file. |
| 27 | Make a usable verified index a startup requirement. |
| 28 | Replace the shell with the RAG process so container signals reach the service directly. |

## Chroma HTTP historical files

The 13 files below still match the amended source digests in `docs/M3_CHROMA_COMMENTS_VALIDATION.json`. That record also names two Python files subsequently changed before this handoff, `services/rag_service/src/app.py` and `services/rag_service/tests/test_chroma_http_serving.py`. Their current explanations appear in those source files.

### `docker-compose.chroma-http.yml`

The `chroma` block owns the restored files and serves the local database over HTTP. Its health check waits for a heartbeat. The `rag_service` block launches the retrieval API with the restored manifest, waits for the database and publishes its own host port. Each YAML line has an inline comment explaining that setting.

### `scripts/check_chroma_peer.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Run inside the explicitly selected caller to check its real network boundary. |

### `scripts/chroma_http_cloud.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Publish the tested image and optionally serve the pinned M3 index on private Cloud Run. |
| 26 | `CloudError` — A cloud boundary that needs a concrete correction, not a silent fallback. |
| 27 | Document A cloud boundary that needs a concrete correction, not a silent fallback. |
| 30 | `now` — Generate timestamps shared by the plan, publication, and verification records. |
| 34 | `read_json` — Require every selected JSON record to have the mapping shape the workflow expects. |
| 41 | `write_json` — Write a complete JSON record through a temporary sibling file. |
| 49 | `command` — Run a provider command with captured output and a finite timeout. |
| 57 | `validate_image_uri` — Constrain image publication to a concrete tagged image in the team registry. |
| 64 | `validate_service_account` — Check the selected runtime identity before making any cloud changes. |
| 70 | `validate_service_name` — Validate the user-selected resource name before passing it to Cloud Run. |
| 75 | `source_selection` — Reconcile the current image-input file set and bytes with the tested local build. |
| 103 | `validate_local_evidence` — Require HTTP and restart evidence that belongs to the selected image and configuration. |
| 110 | `validate_service` — Protect existing services from an unrelated update and require invoker IAM enforcement. |
| 119 | `validate_private_policy` — Reject broad invocation bindings while leaving policy changes to the resource owner. |
| 125 | `check_anonymous_rejection` — Measure whether the actual service URL rejects a request carrying no credentials. |
| 136 | `deploy_arguments` — Construct the explicit deployment request only after an image digest has been recorded. |
| 157 | Finish the return statement opened above. |
| 160 | `CloudWorkflow` — Keep the selected local build, cloud plan, and provider operations together. |
| 161 | `__init__` — Resolve checkout-local files and the named gcloud configuration for this invocation. |
| 167 | `gcloud` — Apply the same team project and CLI configuration to every gcloud subprocess. |
| 170 | `local_state` — Revalidate source files, Docker labels, and local evidence before a cloud step. |
| 193 | `plan` — Load the saved destination and reject drift from the local tested image. |
| 206 | `service` — Read one Cloud Run service and distinguish absence from a permission failure. |
| 220 | `configure` — Inspect the requested repository and runtime account before saving the deployment plan. |
| 238 | `publish` — Push the tested committed image and record the immutable digest returned by Docker. |
| 255 | `deployed_identity` — Match the ready revision, traffic, runtime account, and artifact pins to the plan. |
| 279 | `deploy` — Deploy the selected digest and record readiness while leaving database-query proof pending. |
| 293 | `check` — Verify the private deployed database using the current developer identity. |
| 335 | `collect` — Export only validated cloud results and non-secret deployment identities into Git evidence. |
| 364 | `main` — Parse one explicit cloud operation and report failures with a nonzero exit code. |

### `scripts/chroma_http_stack.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Build, restore, and verify the separate Chroma HTTP service for the M3 handoff. |
| 32 | `StackError` — An actionable failure that preserves unrelated services and existing artifacts. |
| 33 | Document An actionable failure that preserves unrelated services and existing artifacts. |
| 36 | `read_json` — Decode one selected state or evidence file. |
| 40 | `write_json` — Publish a complete JSON record through an atomic file replacement. |
| 48 | `sha256` — Compute a file identity from its exact bytes, including explanatory comments. |
| 52 | `object_hash` — Compute a stable identity for a collection of settings or source hashes. |
| 56 | `now` — Timestamp an observation in a timezone-independent format. |
| 60 | `stamp` — Create a distinct directory name for each attempt and preserve earlier results. |
| 64 | `run` — Run one operation; retain output locally and raise on an actual failure. |
| 65 | Document Run one operation; retain output locally and raise on an actual failure. |
| 86 | `source_hashes` — Hash every Python runtime input, the lockfiles, and the actual Dockerfile. |
| 87 | Document Hash every Python runtime input, the lockfiles, and the actual Dockerfile. |
| 96 | `docker_object` — Read Docker metadata for one explicitly selected resource. |
| 106 | `validate_port` — Validate published host ports before writing persistent session settings. |
| 112 | `validate_retrieval` — Check the RAG response identifies the intended live HTTP collection and real matches. |
| 127 | `initialize` — Create one explicit local serving session, or reuse an identical existing session. |
| 167 | `Stack` — Group operations around one selected checkout and its saved serving session. |
| 168 | `__init__` — Load an existing session before any build, serving, or evidence operation. |
| 178 | `save` — Save changes to the selected session after successful operations. |
| 181 | `attempt` — Allocate a fresh evidence/log directory for one operation. |
| 186 | `require_image` — Require the image to match both the current source bytes and this session owner. |
| 198 | `environment` — Translate session settings into the variables expected by the Compose definition. |
| 210 | `compose` — Run Compose only with this checkout's selected file, project, and environment. |
| 215 | `container` — Resolve exactly one owned container for a named service. |
| 230 | `selection` — Fingerprint the configuration whose success records are reusable together. |
| 237 | `running_identity` — Describe the currently running services and reject a mismatched image. |
| 247 | `build` — Build the locked image and record the source bytes actually used. |
| 267 | `docker_options` — Assemble shared options for disposable test/preparation containers. |
| 283 | `prepare` — Prepare the dedicated server directory from the pinned published snapshot. |
| 303 | `unit` — Run focused serving and restore tests inside the selected image. |
| 317 | `wait_ready` — Poll readiness with a fixed deadline after a start or restart. |
| 332 | `start` — Start or update only the two services owned by this session. |
| 358 | `check` — Verify the database HTTP API and application retrieval against the selected artifact. |
| 406 | `restart_check` — Prove the prepared collection is still queryable after a real server restart. |
| 423 | `attach` — Attach one explicitly chosen existing caller to the owned Docker network. |
| 437 | `peer` — Run a boundary probe inside the actual selected caller environment. |
| 473 | `collect` — Collect only compatible, current small records for a reviewable Git handoff. |
| 566 | `status` — Print a limited non-secret session summary for the operator. |
| 572 | `main` — Parse one explicit workflow operation from the command line. |

### `scripts/chroma_http_v3.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Connect this checkout's common v3 rag_service to the verified separate Chroma server. |
| 20 | `runtime_environment` — Replace the earlier embedded RAG environment with an explicit server connection. |
| 30 | `overlay_text` — Generate a reviewable override without editing the common Compose file. |
| 52 | `resolved_networks` — Resolve logical Compose keys to Docker's actual network names. |
| 64 | `alias_conflicts` — Reject ambiguous service DNS before replacing the current checkout's RAG service. |
| 80 | `V3Integration` — Manage the common v3 RAG service while reusing the separately verified database stack. |
| 81 | `__init__` — Reuse the verified standalone stack's state and artifacts. |
| 91 | `invoke` — Keep Compose interpolation private and the shared project explicit. |
| 94 | `selection` — Bind the integration to the verified stack and current base Compose file. |
| 97 | `require_verified_stack` — Do not connect the common application to an untested or changed server. |
| 108 | `prepare` — Resolve the base networks and then create a strict HTTP override. |
| 133 | `actual_container` — Verify the concrete common RAG service before testing or reporting success. |
| 160 | `start` — Replace only this checkout's common rag_service after standalone verification. |
| 187 | `identity` — Capture the processes participating in this exact integration check. |
| 192 | `check` — Prove common v3 now queries the separate Chroma service. |
| 221 | `peer` — Test the orchestrator's own configured RAG target without changing it. |
| 233 | For script, use 'import json, os, urllib.request # Use only standard-library code inside the existing caller…. |
| 272 | `status` — Show saved evidence and the current common service without starting anything. |
| 278 | `stop` — Stop only the exact common RAG container previously started by this helper. |
| 293 | `main` — Expose small repeatable integration commands. |

### `scripts/nick_chroma_client.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Example direct Chroma client: run in the locked RAG image or a compatible caller environment. |

### `services/rag_service/src/chroma_http_check.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Verify the selected M3 collection through Chroma's actual HTTP interface. |
| 16 | `type_count` — Measure each source type without downloading document text or vectors. |
| 31 | `verify_http` — Measure the live server; optional injected expectations are for isolated synthetic tests. |
| 32 | Document Measure the live server; optional injected expectations are for isolated synthetic tests. |
| 72 | `write_evidence` — Preserve a small result file only after the full live check succeeds. |
| 80 | `main` — Run the same checker from a local probe container or Nick's caller environment. |

### `services/rag_service/src/chroma_server.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Restore the selected M3 snapshot, then run Chroma as a separate HTTP server. |
| 25 | `read_object` — Require ordinary JSON objects for both provenance records. |
| 34 | `validate_prepared` — Check provenance and layout without opening Chroma or claiming a successful HTTP query. |
| 35 | Document Check provenance and layout without opening Chroma or claiming a successful HTTP query. |
| 62 | `prepare` — Restore once into a new directory; reuse matching completed preparation on restarts. |
| 63 | Document Restore once into a new directory; reuse matching completed preparation on restarts. |
| 75 | `server_command` — Keep the real server invocation explicit and testable. |
| 87 | `main` — Provide one entry point for local preparation and local/cloud serving. |

### `services/rag_service/src/vector_db.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Open the versioned index locally or through the explicitly selected Chroma server. |
| 15 | `close_chroma_http_client` — Release the SDK system cache and its HTTP connection pool. |
| 26 | `_http_selection` — Validate connection settings before opening any local or remote database. |
| 66 | `get_chroma_client` — Open the selected SDK implementation without creating any collection. |
| 84 | `get_chroma_collection` — Return the selected collection, using MiniLM for queries against the shared HTTP index. |
| 85 | Document Return the selected collection, using MiniLM for queries against the shared HTTP index. |
| 109 | `retrieve_context` — Query the selected collection and return rule and permit text separately. |
| 110 | Document Query the selected collection and return rule and permit text separately. |

### `services/rag_service/tests/test_chroma_http_server.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Exercise artifact-selection failures and the actual HTTP verification contract. |
| 14 | `prepared_tree` — Create a synthetic prepared layout without opening a database or contacting GCS. |
| 26 | `test_reuses_matching_preparation_without_any_database_or_cloud_client` — Prove that matching prepared state can be reused without downloading it again. |
| 28 | `unexpected_restore` — Replace the restore operation with a function that fails if unexpectedly called. |
| 37 | `test_rejects_wrong_or_partial_existing_receipt_without_overwrite` — Require rejection of inconsistent receipts while preserving them for inspection. |
| 50 | `test_rejects_incompatible_producer_metadata` — Reject producer metadata that cannot describe the selected artifact. |
| 60 | `test_require_prepared_does_not_create_missing_directory` — Ensure prepared-only serving does not initialize missing state. |
| 67 | `test_restore_new_directory_once_with_exact_pins` — Check both exact restore arguments and reuse of the resulting preparation. |
| 70 | `fake_restore` — Simulate the existing restore API and its completed directory layout. |
| 80 | `test_rejects_linked_database_and_linked_restore_root` — Prevent linked roots or linked database files from passing prepared-state validation. |
| 93 | `test_real_server_command_uses_selected_directory_and_port` — Check the actual CLI arguments without starting a Chroma process. |
| 103 | `test_invalid_port_never_launches_server` — Reject an invalid listener configuration before resolving the runtime executable. |
| 108 | `CollectionDouble` — Model the collection API for deterministic checker unit tests without a live database. |
| 109 | `__init__` — Give each test its own independent collection state. |
| 116 | `get` — Model the vector sample and paginated identifier reads used by the checker. |
| 122 | `count` — Expose the collection-wide total independently of each type-specific count. |
| 125 | `query` — Model the result structure of a source-filtered Chroma similarity query. |
| 132 | `ClientDouble` — Model the SDK client boundary used by the live HTTP checker. |
| 133 | `__init__` — Start each client double with matching collection and version settings. |
| 137 | `heartbeat` — Model a successful heartbeat without making an HTTP request. |
| 140 | `get_version` — Expose the configured server-version response for compatibility cases. |
| 143 | `get_collection` — Check how the production checker opens its existing collection. |
| 149 | `embedded_probe` — Replace MiniLM inference with a deterministic dimension-compatible unit-test vector. |
| 154 | `test_http_check_requires_counts_dimension_and_both_known_retrievals` — Prove that success depends on both source types and produces a small evidence record. |
| 164 | `test_accepts_native_rust_api_version_without_mislabeling_package_version` — Keep the observed Rust API version distinct from the installed Python package version. |
| 174 | `test_http_check_rejects_incomplete_or_incompatible_server` — Ensure each failed integrity or retrieval check prevents a success result. |
| 188 | `test_count_detects_duplicate_paged_identifiers` — Detect duplicate identifiers that would make an observed count unreliable. |
| 194 | `test_output_is_a_small_complete_json_record` — Check readable evidence output and cleanup of the temporary write file. |

### `tests/test_chroma_http_cloud.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Exercise cloud destination, privacy, source, and revision boundaries without cloud calls. |
| 19 | `plan` — Build a reusable synthetic deployment plan with no credentials or live cloud requests. |
| 23 | `CloudBoundaryTests` — Test the guards that protect publication, privacy, and deployment evidence. |
| 24 | `test_image_destination_rejects_other_project_and_traversal` — Verify that an image destination must belong to the chosen team project and be unambiguous. |
| 30 | `test_runtime_identity_requires_team_account` — Check the difference between a valid runtime service account and unrelated identities. |
| 37 | `test_source_change_invalidates_selected_image` — Ensure source-file edits invalidate an image that was built from earlier bytes. |
| 53 | `test_new_or_removed_image_input_invalidates_selected_image` — Ensure discovering a new or missing module invalidates an otherwise unchanged source map. |
| 74 | `test_old_local_evidence_does_not_authorize_new_image` — Keep earlier local success records from authorizing a different image. |
| 83 | `test_unrelated_service_and_public_binding_are_rejected` — Test rejection of another service owner and publicly callable invocation policies. |
| 91 | `test_deployment_requires_immutable_image_and_authentication` — Ensure a deployment uses the published digest and retains the private-service flags. |
| 102 | `test_anonymous_success_is_not_private` — Distinguish an anonymously reachable service from one that actually rejects access. |
| 103 | `Response` — Provide a minimal successful HTTP context manager for the privacy-check fixture. |
| 105 | `__enter__` — Implement the interface used by the real urlopen context manager. |
| 107 | `__exit__` — Model normal context-manager cleanup without suppressing raised exceptions. |
| 116 | `test_permission_denied_cannot_be_treated_as_absent_service` — Ensure an inspection permission error cannot be mistaken for an absent service. |
| 123 | `test_ready_revision_must_match_selected_image_and_traffic` — Require the ready revision, image, and traffic destination to match the saved plan. |

### `tests/test_chroma_http_stack.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Test host-side evidence boundaries without starting Docker or contacting Google Cloud. |
| 10 | `load_helper` — Import the actual host helper from this checkout without invoking its CLI. |
| 22 | `valid_response` — Return synthetic retrieval content that meets the handoff validator's shape. |
| 30 | Finish the return statement opened above. |
| 34 | `StackBoundaryTests` — Test local evidence and source-selection boundaries without launching containers. |
| 35 | `test_embedded_or_different_build_is_not_an_http_handoff` — Require a handoff to identify HTTP mode and the correct populated index build. |
| 44 | `test_empty_or_wrong_type_context_cannot_pass` — Require both source categories to contain usable, correctly labeled context. |
| 59 | `test_generation_or_compose_change_invalidates_selection` — Ensure changes to generation settings or Compose invalidate the recorded configuration identity. |
| 79 | `test_local_and_cloud_source_identity_agree_and_detect_changed_input` — Keep local and cloud image-source fingerprints consistent and sensitive to data-source edits. |
| 96 | `test_privileged_or_invalid_host_ports_are_rejected` — Constrain host-port selection to actual nonprivileged integer TCP ports. |

### `tests/test_chroma_http_v3.py`

| Line | Helper or statement |
| ---: | --- |
| 1 | State the module’s scope: Protect common-Compose ownership and stale-evidence boundaries without running Docker. |
| 14 | `AliasOwnershipTests` — Avoid replacing a teammate's service on the shared app-net. |
| 15 | `setUp` — Give every test a synthetic common application and separate Chroma bridge. |
| 22 | `inspect` — Return only explicit fixture resources. |
| 25 | `add` — Model an attached service's actual Compose provenance. |
| 29 | `test_current_checkout_old_rag_can_be_replaced` — The transition may replace the earlier embedded service from this exact checkout. |
| 34 | `test_another_project_rag_alias_is_rejected` — Shared app-net must not silently route requests to a teammate's different container. |
| 38 | `test_same_project_name_from_another_checkout_is_rejected` — Compose project names alone do not prove ownership. |
| 42 | `test_second_chroma_alias_is_rejected` — The application must address the verified database server unambiguously. |
| 47 | `VerifiedStackTests` — Prevent old passing evidence from authorizing a new unverified server configuration. |
| 48 | `setUp` — Prepare two small successful-check records with independent runtime identities. |
| 61 | `write` — Persist each test's intended evidence state. |
| 65 | `test_matching_checks_allow_common_integration` — Permit the next step when evidence and live services agree. |
| 69 | `test_changed_image_or_server_invalidates_previous_checks` — A stale green check must not be reused after a material configuration change. |
