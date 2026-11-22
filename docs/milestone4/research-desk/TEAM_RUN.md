# Run Liam's MS4 Research Desk

[Review the three saved live runs and their chat transcripts](../../evidence/milestone4/research-desk-live/README.md). This option needs no cloud account or running services.

## Start a fresh copy

Use WSL or Linux with Git, Python 3, uv (able to run Python 3.12), GNU timeout, the Google Cloud CLI, and a running Docker engine. Your Google account needs project access to read the deployed model metadata and GCS artifacts, invoke the existing Vertex prediction endpoint, and generate the RAG report with Gemini. Use your own identity. The team's service account key and Liam's local credentials are unnecessary.

```bash
git clone --single-branch --branch feature/liam-m4-research-desk \
  https://github.com/JussanN/ac215_LandmarkersAI.git LandmarkersAI-liam-review &&
cd LandmarkersAI-liam-review
```

If you already cloned into that directory, reuse it. From that review checkout run `git pull --ff-only` on the named branch.

For a quick UI walkthrough of the saved 17 King example, run `bash scripts/m4-research-desk.sh demo` from the checkout and open <http://127.0.0.1:18100/>. This mode uses scripted answers and a saved prediction; changing the proposal requires live mode. Stop demo mode with Ctrl+C before starting the live stack.

For live mode, if this is your first time authenticating on this machine:

```bash
gcloud auth login
gcloud auth application-default login
```

## Terminal 1 · run the local services

From the repo root, run:

```bash
bash scripts/ms4-desk/run.sh all
```

Leave this terminal running. It starts local Docker RAG on 18001, the resolver on 18000, the orchestrator on 18080, and the live Research Desk on 18100. The launcher checks the existing Vertex deployment and retrieves the model schema. First startup may create a Python environment and restore the Chroma snapshot from GCS. Wait for the RAG ready message and the Uvicorn listener on 18100.

## Terminal 2 · check readiness

From the same repo root, run:

```bash
bash scripts/ms4-desk/run.sh check
```

This checks that all services answer, the historical page loads and the RAG container can refresh its own credentials. It warms local retrieval and requires at least one rule and permit match. It does not submit any proposal or chat question. If Docker times out in WSL, confirm Docker Desktop is running and WSL integration is enabled for this distribution, then rerun the check.

## See a result

- For the ordinary UI, open <http://127.0.0.1:18100/>.
- To compare the two live door inputs, open <http://127.0.0.1:18100/assets/door-check.html> and select **Run two live analyses** once. Then save the result as JSON. This submits two proposals. A retry may trigger an additional provider call.
- For the standalone historical window case, open <http://127.0.0.1:18100/precedent-example>.
- To run the regression tests without submitting analyses, use `bash scripts/ms4-desk/run.sh test` after the gateway environment is set up.

For a manual window test, use **17 King Street, New York, NY** and **Replace existing wood windows with double-hung aluminum windows**. For each live result, expand **Service status** and check for an available prediction, available retrieval and a generated report. Network or provider errors can yield partial results even when the local API responds with HTTP 200.

The full door proposal should display the classifier's front-façade limitation. Both door proposals retain their full text for evidence retrieval. The historical permit and archived comparison cards describe their own scopes. Use the retrieved passages to assess the generated explanation.

Stop the local services with Ctrl+C in terminal 1. The existing team Vertex endpoint has a separate lifecycle; coordinate any cloud changes with the team.
