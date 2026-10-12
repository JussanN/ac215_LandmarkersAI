# Team integration: Person 2, Milestone 2

This service was prepared against the source snapshots in
`Landmarkers_Team_Context_20261010T191021Z_88d6d9(4).zip`, captured on
2026-10-10 at 19:10:21 UTC. The source repository is
<https://github.com/JussanN/ac215_LandmarkersAI>.

| Snapshot | Commit |
|---|---|
| `main` | `331baa0aaeb486db6edd266d9822971b81efe296` |
| `data-ingestion` | `8942684602b2a313d3c472cac5c7b3308868ba6b` |
| `rag_service` | `b2e692a5d4ceac185ce080f7d4a36579fd0f3a49` |
| `ui-test` | `1e9d844ac3fb2a2f4bede8d471660dafeac29913` |

The overlay adds `services/rag_service_person2/`. It leaves the existing
`services/rag_service`, modeling, property resolver, and UI files intact. Each
team component has its own Python environment; this repository is not a uv
workspace. Create a new branch from the current `main` and review changes that
have landed after the snapshot before merging.

## Person 1: the implemented model contract

The supplied `modeling/predictor.py` uses a **compact CatBoost classifier with
34 features and sigmoid calibration**, version `prototype-2025-v1`. This is a
change from the earlier XGBoost project plan.

The model estimates the chance of the **Commission review pathway**. It does
not estimate rejection, approve the proposal, determine legal compliance, or
establish fast-track eligibility. Preserve its threshold and operating mode.

The existing producer is called as follows:

```python
from pathlib import Path
from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor

proposal = prepare_proposal(address, proposed_work)
predictor = PathwayPredictor(Path("artifacts/models/lpc_pathway/prototype-2025-v1"))
result = predictor.predict(proposal["model_inputs"], operating_mode="BALANCED")
```

The predictor requires exactly six prepared inputs:

```text
feature_work_tokens
feature_borough
feature_borough_block
feature_is_individual_landmark
feature_is_historic_district
feature_is_scenic_landmark
```

The work tokens are semicolon-delimited values from the saved schema. The
designation fields are categorical strings. Borough/block formatting and allowed
values are validated by the producer. The RAG service does not recreate this
preprocessing or turn unverified UI fields into model inputs.

The following is an **illustrative result**, not output from a live model run.
The threshold is the real BALANCED threshold recorded in the supplied prototype
configuration; the probability is invented solely to show the contract:

```json
{
  "commission_probability": 0.08,
  "predicted_pathway": "COMMISSION_RISK",
  "threshold": 0.031401348693088534,
  "operating_mode": "BALANCED",
  "operating_mode_definition": "Validation-selected policy balancing Commission detection with the share of applications flagged for additional attention.",
  "model_version": "prototype-2025-v1",
  "feature_schema_version": "1.0.0",
  "model_status": "PROTOTYPE"
}
```

An 8% probability is above this operating threshold, so its label is
`COMMISSION_RISK`. Replacing the threshold with 50% would change the agreed
screening policy. `1 - commission_probability` must not be labeled generic
model confidence.

To validate an already-produced result:

```python
from landmarkers_rag.integration import prediction_from_person1

prediction = prediction_from_person1(result)
request_body = {
    "query": "Which retrieved rules apply to the proposed window work?",
    "property_context": {"source": "Person1.prepare_proposal"},
    "prediction": prediction.model_dump(mode="json"),
}
```

Missing metadata is rejected. A label inconsistent with the supplied threshold
is rejected. Absence of an upstream prediction is represented by omitting
`prediction` or setting it to `null`; RAG can still retrieve evidence.

## Optional local model bridge

`landmarkers_rag.integration.create_prediction` loads the team's existing code
and artifacts. It calls `prepare_proposal`, then `PathwayPredictor`, and returns
a complete validated RAG request. It does not download or train a model. The
CLI writes that request for subsequent use with the query endpoint.

Run from the **full team repository root**, with the existing prototype bundle,
the prepared LPC building CSV, the worktype configuration, and working GeoSearch
access available. Install the producer's preparation dependencies in the same
command environment. The basic RAG installation intentionally does not require
CatBoost; the optional `modeling` extra adds a locked model runtime:

```bash
uv sync --project services/rag_service_person2 --locked --extra modeling

uv run --project services/rag_service_person2 --no-sync \
  landmarkers-rag predict \
  --repo-root . \
  --bundle artifacts/models/lpc_pathway/prototype-2025-v1 \
  --address "420 West 45th St, New York, NY" \
  --work "Repair existing windows while retaining their historic configuration" \
  --output services/rag_service_person2/var/request.json
```

The extra packages cover the model runtime; additional dependencies declared
by the team's `data/preparation/pyproject.toml` may be required. Use that actual
file from the full checkout. Compatibility with the producer's training/runtime
environment and serialized calibration bundle has not been verified because the
actual bundle was excluded from the ZIP. Compare the producer's lockfile, retain
compatible package versions, and test the real bundle before shipping the combined
runtime. The command uses default operating mode
unless an explicit `--operating-mode` is supplied. Relative `--bundle` paths are
resolved against `--repo-root`.

Send the generated body to the RAG endpoint, after starting the RAG service and
indexing its corpus:

```bash
curl --fail-with-body http://localhost:8002/query \
  -H 'Content-Type: application/json' \
  --data-binary @services/rag_service_person2/var/request.json
```

Preparation failures, missing files, unsupported worktype inputs, failed model
validation, and GeoSearch failures stop this command. It never replaces those
errors with a made-up score. The prepared proposal context is included without
`model_inputs`, retaining unknown/null property fields. Review its fields before
saving traces of real user proposals.

### Local SHAP

Add `--include-shap` to request local feature contributions. The helper uses the
same saved transformer and model, retaining only the selected model's
categorical columns when constructing the CatBoost `Pool`.

The returned `prediction.shap_factors` contains every model feature contribution
for this one proposal, sorted by absolute contribution. It is not truncated.
`property_context.model_explanation_metadata` records the baseline raw margin,
reconstructed raw margin, feature counts, and interpretation. The current model
has 34 features; the request schema allows up to 100.

Each contribution uses `scale: "raw_margin"`. Its sign is an association with
the **uncalibrated** CatBoost output. It is not a percentage-point change in the
calibrated probability or a causal reason for Commission review. The existing
`modeling/feature_selection.py` also computes global validation-sample SHAP
summaries; those must not be substituted for this per-proposal explanation.

## Property resolver boundary

The team's existing property resolver has `GET /health` and `POST /resolve`:

```json
{"address": "420 West 45th St, New York, NY"}
```

Its response contract includes `input_address`, `normalized_address`, `borough`,
`borough_code`, `block`, `lot`, `bbl`, `latitude`, `longitude`, `source`, `status`,
and `message`. `status` is `resolved`, `invalid_address`, `not_found`, or `error`.
Not all resolved addresses have BBLs. Resolution alone does not establish LPC
designation. The producer's `prepare_proposal` helper additionally looks up LPC
building data and prepares model inputs; the snapshot documentation says it
calls the GeoSearch Python helper directly rather than the resolver's HTTP API.

The local bridge deliberately uses that existing preparation path. It does not
make a second HTTP resolution or infer designation from an address match.

## UI handoff

Version 0.2.4 adds `grounding_review`, `property_screening` and `usage_by_stage`.
Render final `answer` only; do not fall back to the trace's unreviewed draft when
review fails. Show filtered/unavailable review status, withheld counts and manual
review requirements. Even an automated `passed` result has
`semantic_verification=false` and is not a verified legal answer. Supplied
property lookup data appears separately as `supplied_unverified`; general rule
citations do not verify that property's address or designation. The existing
model result and its SHAP factors stay in `model_screening` unchanged.

The supplied `ui-test` branch is a static HTML/CSS/JavaScript preview. Its chat
handler has no backend call. The 72%/28% pathway bars, 82% confidence, permit
dockets, and similarity percentages are mockup data, not evaluated results.

The new Person 2 API contract is a proposed integration point for the teammate
who owns the UI. The following replacement for the preview's `sendChatMessage`
illustrates a first connection; it is **not applied to teammate files**:

```javascript
async function sendChatMessage(message) {
  const reply = document.querySelector("#chat-reply");
  reply.hidden = false;
  reply.textContent = "Retrieving evidence…";
  try {
    const project = readSavedProject();
    const response = await fetch("http://localhost:8002/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: message,
        property_context: {
          source: "UI user input; unverified",
          address: project.address ?? null,
          district: project.district ?? null,
          work_type: project.workType ?? null,
          proposed_work: project.description ?? null,
          visibility: project.visibility ?? null
        }
      })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(JSON.stringify(result));
    // Start with the full response to inspect the agreed schema. Use textContent
    // so generated prose and user inputs are not executed as HTML.
    reply.textContent = JSON.stringify(result, null, 2);
  } catch (error) {
    reply.textContent = `Unable to retrieve evidence: ${error.message}`;
  }
}
```

The default allowed browser origins are `http://localhost:8080` and
`http://127.0.0.1:8080`. Set `CORS_ORIGINS` to the actual UI origin when using a
different port. A deployed browser must use a public API URL; `localhost` refers
to the browser user's computer.

For a richer UI, render the answer, citation/source details, missing information,
limitations, and trace ID. Display the original validated model result in a
separate panel. Omit the placeholder confidence indicator. A future backend
orchestrator can prepare proposals and add `prediction` to the RAG request; the
browser should not fabricate model fields or hold Google credentials.

## What the supplied ZIP cannot verify

The context collector excluded the `data/` source subtree, datasets, model
artifacts, source PDFs, credentials, real run logs, and evaluation benchmark
data. In particular, `data/preparation/prepare_proposal.py` is documented but
absent. The snapshot includes no model prediction HTTP endpoint.

The adapter tests use controlled fake producer objects to check field handling,
threshold consistency, unavailable-component errors, and SHAP schema alignment.
They do not prove a live Person 1 inference or address-to-answer integration.
Later user-side runs verified real rule ingestion, retrieval and Gemini execution.
The v0.2.3 audit `c62d737d868543c28a4bc7696252d0d9` preserved all 34 supplied SHAP
factors through request, prompt and response; its model screening was `STAFF` at
1.0329866% Commission probability against a 3.1401349% threshold. That payload
handoff does not establish independent property verification, causal SHAP
interpretations, answer faithfulness or complete team orchestration.

The same audit found a property-citation error and scope errors. Version 0.2.4
adds the review/filtering stage described in
[GROUNDING_UPDATE_v024.md](GROUNDING_UPDATE_v024.md). Its live verification is
pending. Offline fake-review tests and current CI do not prove real semantic
quality or the whole team's one-command startup.

For the teammate handoff, request the existing prototype bundle, the prepared
building CSV, the full preprocessing source, and a reviewed example proposal.
Then save a real end-to-end trace and record the exact Git revision, bundle
version, source hashes, and service configuration used.
