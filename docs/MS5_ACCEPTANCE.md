# Test the public Research Desk

Run from the repository root. The checks use the same API routes and session cookie as the browser UI.

## Before merging

Run the pull-request test with Docker Compose v2 and Python 3. The first run downloads the Desk and orchestrator build dependencies.

```bash
bash scripts/ms5_integration/run.sh
```

The test starts five HTTP services. It sends a window replacement proposal for 17 King Street through Research Desk, address resolution, model input preparation, the classifier and the RAG handler. It checks the returning browser can reopen the analysis and a fresh browser gets 404. It checks a malformed address returns the expected correction and that the comparison chat quotes a retrieved permit attached to that proposal.

The classifier uses the small CatBoost model and calibrator checked into MS4. The NYC GeoSearch response, prepared building row, Chroma results and Gemini report are fixtures. The comparison chat uses the Desk's deterministic comparison code. The three Python backend HTTP handlers and classifier share the orchestrator image for this test. Each runs in a separate container. CI also tests production images separately. The PR check needs no cloud account. Allow Docker enough disk space for its build cache.

## After deploying

The release uses these stricter checks on the public URL. Use the same command again after changing a public route or before the booth opens. Live analysis invokes the deployed classifier and Gemini. The additional quick chat uses the quick review model once. Allow up to six minutes. Set the expected version to the release ID from the model training job when checking a rollout. The rollout script sets it automatically.

```bash
# APP_URL is your public Research Desk origin and EXPECTED_MODEL_VERSION is the release ID.
set -o pipefail
mkdir -p var/ms5/evidence
EXPECTED_MODEL_VERSION="${EXPECTED_MODEL_VERSION:?set the model release ID}" \
  python3 scripts/ms5_integration/check.py --url "${APP_URL:?set the public URL}" --live \
  | tee var/ms5/evidence/public-acceptance.json
```

A pass requires a resolved Manhattan address, a usable score from the expected model, both permit and rule records with original IDs, a generated report and an actual quick model round. The chat must cite text from a source returned for this analysis. A saved answer after a provider error, a demo replay, or a partial retrieval makes the check fail. The success JSON includes the release ID and source IDs. The model's output and IDs may change with the release.

If the score is missing, compare the running classifier's model version with the published release. For missing citations, check the RAG manifest and the live collection. For a chat failure, check the configured Desk model IDs, service identity and quota. A cookie that works for one request and fails for the next can indicate multiple Desk processes. MS4 keeps signed sessions and analyses in one process. Keep one Desk pod with one worker and use a stateless backend for the scaling demonstration.

The HTTP check confirms the public API responds behind the UI. For the showcase, open the public page on a separate browser or phone, submit the proposal, open the chat window, and try Council mode separately if you plan to demonstrate its four roles. Keep a screenshot of the real result with the deployed URL visible.
