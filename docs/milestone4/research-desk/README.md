# LandmarkersAI Research Desk

A local prediction page and research chat for the AC215 Milestone 4 application. The desk runs at **http://127.0.0.1:18100**. In live mode the proposal goes to Liam’s existing orchestrator at **http://127.0.0.1:18080/analyze**. The independent frontend lets Jussan develop the team’s UI while Liam tests the backend and council.

![Prediction, session-bound chat and multi-model review](architecture.png)

The editable diagram is [architecture.svg](architecture.svg).

## Start with the saved case

From the repository root in WSL:

```bash
bash scripts/m4-research-desk.sh test
bash scripts/m4-research-desk.sh demo
```

The launcher uses the existing MS4 gateway venv if its imports are present, otherwise it uses `uv` with the service requirements. Set `DESK_PYTHON` to select a prepared Python 3.12+ executable. This prototype supports one worker. `DESK_PORT` changes the desk port.

For a containerized **demo** the equivalent foreground command is:

```bash
docker compose -f compose.liam-research-desk.yml up --build
```

Run one of these options at a time on port 18100. The separate Compose file packages this desk’s offline demo. The team’s full-stack Compose, CI and MS5 deployment are separate integration tasks.

1. Select **Analyze proposal** on the supplied 17 King Street case. The replay should show staff review, approximately **0.667%** commission-hearing probability and **3.103%** threshold.
2. Open the chat window. Click **Explain this prediction**. Switch to **Council** and type “Which permit examples were retrieved, and how closely do they match my proposal?” Open the cited excerpts and individual findings.
3. Edit the work in the main window while the chat is open. The old conversation disconnects. In demo, restore the exact sample and analyze again. In live mode, submit the edited work to obtain a fresh result.
4. Use **Open in this page** for a side panel or if the browser blocks popups. Browsers that disable separate-window sizing may open the chat in a new tab.

## Run against your MS4 services and Vertex

Commands below assume the existing local RAG, property resolver, gateway and GCP Application Default Credentials used in Liam’s successful MS4 capture. In a new terminal check the services:

```bash
cd "$HOME/projects/LandmarkersAI-m4-liam"
for port in 18001 18000 18080; do
  echo "$port"
  curl -fsS --max-time 10 "http://127.0.0.1:$port/health" || echo "Check service on $port"
  echo
done
```

If they are running, go straight to terminal C. A successful gateway health check confirms the process is up. A completed live analysis and a live Council reply verify the model paths for the chosen case.

**Terminal A, if RAG is stopped**

```bash
cd "$HOME/projects/LandmarkersAI-m4-liam"
bash scripts/m4-run-rag-local.sh
```

The existing branch script builds the RAG image and restores its configured Chroma snapshot. It expects the credential file used by the earlier capture. Allow it to finish restoration. If ADC has expired, renew it with `gcloud auth application-default login` using the account that can access your course project.

**Terminal B, if the resolver and orchestrator are both stopped**

```bash
cd "$HOME/projects/LandmarkersAI-m4-liam"
bash scripts/m4-desk-upstream.sh
```

This starts the original MS4 resolver and orchestrator on ports 18000 and 18080. It creates the gateway venv when missing, and honors an existing `ENDPOINT_NAME` override for a redeployed CatBoost endpoint. If just one service is missing, start that service individually with the same variables shown in this script. Ctrl+C stops both processes started by the script.

**Terminal C, live web app**. Stop any demo already listening on 18100 first. These example model IDs use two different Google models. Access depends on your project, region and quota. You can substitute models your project already serves. The model IDs do not change the Vertex endpoint for CatBoost.

```bash
cd "$HOME/projects/LandmarkersAI-m4-liam"
export DESK_PROJECT=apcomp-215-508000
export DESK_LOCATION=global
export DESK_ANALYZE_URL=http://127.0.0.1:18080/analyze
export DESK_ANALYST_MODEL=gemini-3.1-flash-lite
export DESK_REVIEWER_MODEL=gemini-3.5-flash
export DESK_CRITIC_MODEL=gemini-3.5-flash
export DESK_CHAIR_MODEL=gemini-3.5-flash
export DESK_CHAIR_THINKING_LEVEL=HIGH
bash scripts/m4-research-desk.sh live
```

The live client uses ADC on the server. `DESK_CHAIR_THINKING_LEVEL=HIGH` requests higher inference effort on the chair call for supported models. Unset the variable to accept the model default. Use the same address as the saved sample for your first live run and record the **actual** returned score, threshold, evidence and role model IDs. The popup can ask about any result the gateway returns. A failure in chat preserves the displayed prediction. If Council is unavailable, check the two distinct model IDs, ADC, project/region access and the server logs. A model/version/permission failure can surface only when making a real call.

Official model references: [model lifecycle](https://cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions) · [thinking levels](https://cloud.google.com/vertex-ai/generative-ai/docs/thinking).

## What the windows exchange

| Step | Data and behavior |
| --- | --- |
| Submit the main form | `POST /api/analyze` accepts `address` and `proposed_work`. Live mode forwards both once to the original orchestrator. Demo requires the exact saved sample. |
| Display the result | The desk normalizes the address, proposal, probability, classifier pathway, operating-mode label, returned threshold, service states, report and source excerpts. It stores an immutable snapshot and returns its opaque `analysis_id`. Probability and threshold are fractions in JSON and percentages in the UI. |
| Open the chat | The child sends a readiness message. The main page sends its current result ID, window revision and display history to that child, using same-origin and window identity checks. The chat loads `GET /api/results/{id}` using the session cookie. |
| Ask a question | `POST /api/chat` takes `analysis_id`, `question`, `mode` and an optional `previous_turn_id`. The server resolves the result and up to three prior exchanges for that conversation. The displayed transcript is never accepted as the source of model inputs. |
| Show the findings | The server returns `analysis_id`, `turn_id` where applicable, `answer`, `status`, `citations`, `rounds` and `limitations`. Source buttons open the excerpt from this result. Edits and reanalysis invalidate the old frontend context. Late replies for a previous result are discarded. |

A result can have both an unavailable model prediction and usable evidence. Show each service state. A zero probability is valid. In this MS4 gateway an omitted threshold can be filled with zero, so an ambiguous zero threshold is hidden with a warning. Its operating-mode label alone cannot verify which threshold policy reached Vertex. The generated LPC report can help identify a claim to check. Only retrieved passages can be cited as evidence. The demo sample comes from `docs/evidence/milestone3/orchestrator-17-king/{request,response}.json`; the response permits refer to other properties.

## How the research council works

| Stage | Model setting | Task |
| --- | --- | --- |
| Quick | `DESK_ANALYST_MODEL` | Answer in one call. |
| Council, independent pass | `DESK_ANALYST_MODEL` and `DESK_REVIEWER_MODEL` | In parallel, one checks the regulatory passages and one reviews what the classifier output can establish. Neither sees the other’s initial response. |
| Challenge | `DESK_CRITIC_MODEL`, defaults to the reviewer model | Read both reviews, identify an unsupported inference, and flag missing facts or disagreements. |
| Adjudication | `DESK_CHAIR_MODEL` | Read the original evidence, both reviews and the challenge. Answer the question, preserve unresolved issues, and cite supporting passages. |

Council requires at least two distinct configured model IDs. You can configure up to four for Council. The UI exposes concise public findings and citations. The provider’s private reasoning is excluded. The server checks each cited source ID and quote and formats numeric classifier facts directly from the snapshot. Quote matching establishes provenance. A human still needs to check that a passage actually supports a claim. If a role fails validation or times out, the API returns partial or unavailable status. A changed proposal requires a fresh analysis.

In live mode each model selects passage keys. The server expands those keys to the exact saved text for display. If a required review fails, open **Limitations** for the role and error category. The terminal running the Research Desk also logs that category. A source or verification question can still be answered directly from the saved excerpts. The response records its origin as `saved_analysis` or `partial_review`, and preserves the model review status for evaluation. A fallback with supporting citations can be used in the next turn.

One Council question uses up to four generation requests. Quick uses one. Follow-ups reuse the saved result and do not rerun geocoding, CatBoost or Chroma. Per worker the service admits two concurrent live questions, with a 75-second limit per role and a 180-second limit for one question. Repeated review by related models can reproduce the same mistake. Assess the benefit on representative cases before making Council the default.

## Evaluate and collect evidence

Open a second terminal while the desk is running:

```bash
cd "$HOME/projects/LandmarkersAI-m4-liam"
mkdir -p var/milestone4
run_dir=$(mktemp -d "$PWD/var/milestone4/desk-eval-XXXXXX")
python3 scripts/m4-eval-research-desk.py \
  --output "$run_dir/comparison.json" --blind-output "$run_dir/blind-review.json"
```

This demo run makes one saved analysis, asks three questions in both modes, checks IDs/quotes/thresholds and records latency and answers. For a deliberate paid evaluation run the **live** server, make a fresh directory, and add `--live` to the same evaluator command. That run can issue up to **15 chat generations plus one upstream analysis**, which has its own model and report calls. Two team members can independently score the blinded responses before opening the answer key in `comparison.json`. Grade source applicability, prediction fidelity, and missing facts. This small comparison is a smoke test. To claim a prediction improvement, compare a separately versioned predictor on held-out labeled cases using the same split and calibration metrics.

**Native popup and drawer check**, with the **demo server** running:

```bash
npm install --prefix var/milestone4/desk-browser playwright
var/milestone4/desk-browser/node_modules/.bin/playwright install chromium
NODE_PATH="$PWD/var/milestone4/desk-browser/node_modules" \
  node services/research_desk/tests/browser_demo.cjs
```

The Playwright script exercises a real second window, buttons, typed follow-ups, the blocked-popup drawer, another browser session and a deliberately delayed answer. If Chromium reports missing Linux system dependencies, use the Playwright install command with `--with-deps chromium` on that machine. For a class demo capture the main prediction and the popup, then expand a Council challenge and its cited excerpt. Record whether the run used demo or live mode.

## Integrate the team’s final templates

The two HTML views and their CSS live under `services/research_desk/ui/`. The team can replace markup while preserving its element bindings, or call the same four API routes from its frontend and use its own components. Keep the page and chat on one browser origin. The launcher uses a single worker with a random session signing key, a 30-minute result TTL, capacity of 128 analyses and up to 32 turn IDs per result. After a restart, run the analysis again. For a multi-replica MS5 deployment, share both the signing key and the ownership-scoped, expiring store (for example Redis) across replicas and add deployment-level access and quota controls. Keep the same browser/API contract.

To review this increment before sharing:

```bash
git add -- compose.liam-research-desk.yml services/research_desk \
  docs/milestone4/research-desk scripts/m4-research-desk.sh \
  scripts/m4-desk-upstream.sh scripts/m4-eval-research-desk.py
git diff --cached --check
git diff --cached --stat
git commit -m "Add linked prediction and multi-model research chat prototype"
git push -u origin feature/liam-m4-research-desk
```

Use this as a separate review branch. In a pull request targeting Liam’s MS4 branch, reviewers can see just the desk increment.
