# Run the live LandmarkersAI Research Desk

[Follow one proposal through the annotated code](READ_THE_CODE.md)

Start the application from the repository root in WSL, Linux, or Windows Git Bash.

```bash
# Start the live stack with the default foreground action.
bash scripts/m4-compose.sh
```

Wait for startup, then open <http://127.0.0.1:18100/>. For the API documentation, open <http://127.0.0.1:18080/docs>. The shell launcher verifies the classifier schema and runs one Docker Compose project, `landmarkers-ms4`, using the root `docker-compose.yml`. Leave this terminal running. For detached mode use `bash scripts/m4-compose.sh up -d`.

## First use on a teammate's computer

Install Docker Engine with Compose v2 or enable Docker Desktop's WSL integration. Install Python 3 and the Google Cloud CLI in the shell where you run the launcher. The project is `apcomp-215-508000`. Each teammate uses their own authorized account with access to the existing Vertex deployment, its model artifacts, prepared datasets, pinned RAG snapshot and Gemini models.

```bash
# Select the CLI identity used to verify the deployed model and its schema.
gcloud auth login
# Create the local application credentials that Compose mounts for the services.
gcloud auth application-default login
```

The launcher verifies the model using the CLI identity and mounts the application credential file read-only for the cloud clients inside Docker. If your ADC file is in a custom location, set `LANDMARKERS_ADC_FILE` to its absolute host path. Keep credentials outside the repository. Stop older local copies of these four services using their original terminals before the first start. The new stack publishes loopback ports 18100, 18080, 18000 and 18001.

## Runtime

| Container | Connection |
|---|---|
| Research Desk | The browser sends proposals and questions to the same origin on port 18100. The gateway sends proposals to `http://orchestrator:8080/analyze`. |
| Orchestrator | Calls `http://property_resolver:8000/resolve`, the team's existing Vertex classifier, and `http://rag_service:8001/query`. Passes the prediction and original proposal to RAG. |
| Property resolver | Serves lookups locally and calls NYC GeoSearch for address data. |
| RAG | Restores the pinned GCS snapshot at startup, opens embedded Chroma in the container, retrieves rule and permit passages locally, and calls Gemini to generate the report. |

Docker may take several minutes to build images on first use. The RAG service restores a verified snapshot into its container. The embedding model is downloaded on first retrieval and cached in a named volume. Live analysis and chat use the existing cloud services and can incur charges. Scaling, deployment and retraining are outside this local launcher.

## Verify your checkout

In a second terminal at the repository root, run:

```bash
# Display each container’s state before probing its endpoints.
bash scripts/m4-compose.sh status
# Check health, historical examples and local retrieval without submitting a proposal.
bash scripts/m4-compose.sh check
```

The check exercises the live UI configuration, the historical case page and data, the service health endpoints, and a local retrieval. Expect four running services, a ready embedded index (the pinned snapshot contains 21,127 records), and at least one rule and one permit result. The check submits no classifier prediction or Gemini generation. It cannot establish whether a live model call will succeed.

1. **Window case.** On the main page, enter `17 King Street, New York, NY` and `Replace existing wood windows with double-hung aluminum windows`. Open Service status. Expect prediction and retrieval to be available and the report to be generated. Open one source, then open the chat and ask “Which retrieved passage supports the report?” Verify it uses this address and result. A partial or unavailable answer counts as degraded even if HTTP returned 200.
2. **Door cases.** Open <http://127.0.0.1:18100/assets/door-check.html>. Select **Run two live analyses** once. The tool compares the door proposals for 420 West 45th Street with and without “on the front facade” and can save the results. Inspect the classifier limitation on the full proposal, the retrieved sources, generated report and precedent comparison for each. These are two live proposals. A retry may issue an additional classifier call.
3. **Proposal and chat.** Open the chat attached to each result. Ask “Which permits were retrieved for this proposal?” Match the returned permit IDs and addresses to **Compare precedents** on that result. Check the displayed message if retrieval returned no permits or the retrieval service was unavailable.
4. **Historical examples.** Open the Historical examples link to inspect the 711 Walton Avenue window hearing and the 249 Church Street entryway and canopy hearing. Each includes its recorded outcome and sources. [Historical examples in the local Desk](http://127.0.0.1:18100/precedent-example).

For a TA or team walkthrough, record the branch commit, result status and one source excerpt with the UI screenshot. Keep the original prediction and any partial service status visible.

## Troubleshooting and shutdown

- For startup failures, use `bash scripts/m4-compose.sh status` and `bash scripts/m4-compose.sh logs`. Both commands work without local Google credentials. Docker health checks delay downstream services until their dependencies are ready.
- If the schema verifier reports a changed Vertex deployment, compare the active model and its registered schema before using the front-facade adapter. Shortening the proposal is unnecessary.
- If a report is unavailable, inspect the RAG log and the retrieval check. If a council role hits a quota limit, the chat shows partial status. Retain the prediction and evidence that actually returned.
- To stop the project and preserve its cache, use `bash scripts/m4-compose.sh down`. Existing Vertex deployments have a separate lifecycle.
- For the saved offline walkthrough on the same port, stop the live project, then run `bash scripts/m4-research-desk.sh demo`.
