# Liam's RAG and API handoff

This increment implements the RAG response contract, response examples, and focused backend checks discussed for Milestone 4. It uses the submitted Milestone 3 code at `a7e4ca9600a58f1b8b66d62571a58737fa77fdfc` as its baseline. The screenshots available when preparing the bundle show the earlier blank task table. Compare this scope with the responsibilities you entered in the shared Doc.

## What to hand over

| Recipient | Files or result | What this lets them do |
|---|---|---|
| Nick | This API contract and `examples/*.json` | Wire the form and render prediction, evidence, and report states. |
| Meghan | `tests/application/`, `scripts/m4-test-liam.sh`, and its coverage output | Add Liam's tests to the shared CI workflow and combine backend coverage. |
| Jussan | The runtime diagram, full service URL settings, and a live capture | Connect the services in the team's local startup flow and document the final architecture. |

The local capture command records the current service output. The historical examples document the prior submission. Test fixtures exercise the application's normal HTTP handlers with controlled provider responses. Each serves a different verification purpose.

## Browser API

`POST /analyze` accepts a JSON object.

| Field | Type | Meaning |
|---|---|---|
| `address` | Required nonempty string | NYC property address for resolution and LPC building lookup. |
| `proposed_work` | Required nonempty string | Proposed work used for model features and retrieval. |
| `operating_mode` | Optional string | Defaults to `BALANCED`. The existing gateway passes this label to RAG and includes it in the response. |

Use `examples/analyze-request.json` for the shared 17 King Street request. The gateway currently calls Vertex with `instances` only. Its echoed `operating_mode` field does not establish which threshold policy the deployed predictor actually used. Coordinate policy forwarding with the model owner before claiming a selectable operating mode works end to end.

The response keeps the existing fields and adds explicit component states and structured evidence.

| Response field | Shape and interpretation |
|---|---|
| `property` | Existing resolved property object, including address, borough, block, lot, and BBL when available. |
| `lookup` | Existing LPC lookup object, including `lpc_match_found`, `matching_record_count`, `designation_types`, and `designation_names`. |
| `prediction` | Usable model fields, or a failure object with `model_status` and `error`. A measured probability of `0.0` remains valid. Missing, invalid, or nonfinite scores become an unavailable prediction. |
| `retrieved_evidence.rules` | Retrieved rule text or `null` when unavailable. Legacy error placeholders can remain as text for compatibility. Component states determine availability. |
| `retrieved_evidence.permits` | Retrieved permit text or `null` when unavailable, with the same legacy behavior. |
| `retrieved_evidence.matches` | `{ "rule": [...], "permit": [...] }`. Each match carries `id`, `document`, `metadata`, and `distance`, when supplied by RAG. |
| `retrieved_evidence.index` | RAG's observed collection and selected artifact information, or `null` when absent. |
| `report` | Generated text, the existing prediction-unavailable notice, or `null` when a report could not be produced. |
| `component_status` | Object containing the `prediction`, `retrieval`, and `report` states below. |
| `warnings` | List of stable codes for user feedback and automated checks. |

Chroma distances are retrieval distances. Display them with that meaning if needed. Citation details belong in each match's `metadata` and original `document`. Legacy M3 responses lack these structured matches and index fields, so their empty arrays and `null` index do not imply that the underlying historical request returned no text evidence.

| State field | Values | UI behavior |
|---|---|---|
| `component_status.prediction` | `available`, `unavailable` | Show the estimated pathway and score only when available. |
| `component_status.retrieval` | `available`, `partial`, `unavailable` | Show both evidence groups, one available group with a missing-source message, or an unavailable message. |
| `component_status.report` | `generated`, `skipped`, `failed` | Show generated report text, the prediction-unavailable notice, or a report failure message. |

| Warning code | Meaning |
|---|---|
| `FRONT_FACADE_NOT_MODELED` | The local classifier adapter omitted the separate front-facade token for the verified model vocabulary. Evidence retrieval uses the full proposal. |
| `PREDICTION_UNAVAILABLE` | A usable upstream pathway prediction is missing. |
| `RAG_EVIDENCE_PARTIAL` | One of the rule or permit evidence groups is missing. |
| `RAG_EVIDENCE_UNAVAILABLE` | Usable retrieval evidence is unavailable. |
| `REPORT_SKIPPED` | Generation was intentionally skipped because the prediction was unavailable. |
| `REPORT_UNAVAILABLE` | Generation or its upstream dependency failed. |

`POST /analyze` retains HTTP 200 for completed pipeline responses that contain partial results. Inspect `component_status` before presenting a complete result. FastAPI returns HTTP 422 for request validation failures. Unhandled proposal preparation or other gateway failures retain HTTP 500. A lookup with `lpc_match_found=false` is separately visible in `lookup`; the UI should explain the missing LPC match.

`GET /health` checks gateway process liveness. It does not verify Vertex, retrieval, or Gemini readiness. `GET /openapi.json` exposes the gateway's current generated API description.

## RAG API used by the orchestrator

`POST /query` accepts `query` plus optional object-valued `property_context` and `prediction`. The query must be a nonempty string. A supplied `prediction.commission_probability` must be a finite number from zero through one, excluding booleans. `POST /retrieve` accepts the same shape and returns retrieval without calling Gemini. `POST /` remains a generation-route alias.

The existing text fields are `retrieved_rules` and `retrieved_permits`. Both successful retrieval routes include `matches` and `index`.

| RAG field | Meaning |
|---|---|
| `retrieval_status` | `available` when rules and permits are present, `partial` when one group is present, `unavailable` on retrieval failure. |
| `report_status` | `generated` after usable report text is returned, `skipped` for retrieval-only or missing prediction, `failed` when the request cannot produce a report. |
| `generation_performed` | `true` after successful report generation, otherwise `false`. A failed generation attempt still reports `false`. |
| `report` | Present for generated text and the existing prediction-unavailable notice. It is omitted from `/retrieve` and failed RAG responses. |

| RAG HTTP result | Response behavior |
|---|---|
| 200, complete prediction and evidence | Report text plus evidence and artifact metadata. |
| 200, missing prediction | Evidence remains available, report generation is skipped, and the existing notice is returned. |
| 200, only one evidence type | Partial evidence remains available. A usable prediction still permits report generation with that retrieved context. |
| 400 `INVALID_REQUEST` | Invalid body, query, context, or supplied probability. Retrieval and generation are skipped. |
| 502 `RAG_GENERATION_FAILED` | Retrieved evidence and metadata remain in the JSON response. Report text is omitted. |
| 503 `RAG_RETRIEVAL_FAILED` | Retrieval or index access failed, or both evidence groups are empty. Generation is skipped. |

`GET /health` and `GET /` verify the selected Chroma collection and its manifest. They return HTTP 503 with `RAG_INDEX_UNAVAILABLE` when readiness fails. Unknown RAG routes retain HTTP 404.

## Data and runtime flow

The submitted RAG collection contains Title 63 chunks and permit records distinguished by metadata `type`. Retrieval reserves two result slots for rules and two for permits. The selected collection must already exist. Serving a request does not rebuild the index.

```mermaid
flowchart TD
%% The first line arranges data preparation and request paths from top to bottom.
%% Start index preparation with the Title 63 source material and historical permits.
    A["Title 63 and permit records"] --> B["Chunk and embed"]
%% Capture the indexed chunks and embeddings in a versioned snapshot.
    B --> C["Versioned Chroma snapshot"]
%% Verify the snapshot identity and integrity when restoring it for use.
    C --> D["Restore and verify manifest"]
%% Read rules and permits from the restored collection.
    D --> E["Retrieve rules and permits"]
%% Resolve the submitted site and prepare the classifier input from the proposal.
    F["Address and proposed work"] --> G["Prepare property and predict pathway"]
%% Use the proposal workflow to request supporting evidence.
    G --> E
%% Use retrieved material when preparing the report.
    E --> H["Generate report with evidence"]
%% Return the result with status information and evidence references.
    H --> I["Return states and citations"]
```

```mermaid
sequenceDiagram
%% The first line selects a sequence diagram for the calls made during one proposal.
%% Identify the browser as the report’s consumer.
    participant U as Browser
%% Introduce the orchestrator that coordinates the request.
    participant O as Orchestrator
%% Group the property lookup and model scoring steps in this diagram.
    participant P as Property and model
%% Identify the evidence retrieval service.
    participant R as RAG service
%% Identify the generator used for report text.
    participant G as Gemini
%% Submit the analysis request from the browser.
    U->>O: POST /analyze
%% Ask the property and model components for a resolved property and prediction.
    O->>P: Resolve property and predict
%% Return the property data and model result to the orchestrator.
    P-->>O: Property, lookup, prediction
%% Send the proposal context to the RAG query endpoint.
    O->>R: POST /query
%% Read the local Chroma index and fetch supporting passages.
    R->>R: Verify Chroma and retrieve evidence
%% Begin the branch where the report can use evidence and a prediction.
    alt Retrieval and prediction usable
%% Supply the proposal, model result and evidence to the generator.
        R->>G: Proposed work, prediction, evidence
%% Return the generated report or a generation failure.
        G-->>R: Report text or provider failure
%% Select the alternate branch when scoring is unavailable.
    else Prediction unavailable
%% Preserve retrieved evidence while skipping a prediction-dependent report.
        R->>R: Preserve evidence and skip generation
%% Join the success and unavailable-prediction paths.
    end
%% Return the retrieved evidence with component state and metadata.
    R-->>O: Evidence, report state, metadata
%% Expose both existing result fields and the per-component outcome to the browser.
    O-->>U: Existing fields and component_status
```

The gateway first attempts the remote property resolver, then calls local `prepare_proposal`, which performs its own property resolution and lookup. The returned `property` and `lookup` come from local preparation. RAG's property context also uses information from the remote resolver. This existing duplication should be considered when comparing property fields between services.

## Local settings and live verification

Jussan's runtime should supply full URLs, including their routes.

```bash
# Inside the Compose network, address the resolver by its service name.
export PROPERTY_RESOLVER_URL=http://property_resolver:8000/resolve
# Send evidence requests to the local RAG container’s query route.
export RAG_SERVICE_URL=http://rag_service:8001/query
```

These service names apply inside the Compose network. Host processes use the team's published localhost ports. The M4 gateway omits Google ID tokens for configured HTTP service URLs. HTTPS calls obtain an ID token for the service origin, such as `https://SERVICE.run.app`, while retaining the full route for the request. Vertex and Gemini still need the appropriate runtime identity and permissions. `ENDPOINT_NAME` can select the configured Vertex endpoint.

Use the team's selected snapshot, including its published manifest and generation. The RAG health response exposes its observed count, selected collection, and manifest identity. Check those values against the intended artifact before recording a live result.

From the repository root, run the focused backend checks.

```bash
# Run the MS4 API contracts and focused coverage checks.
bash scripts/m4-test-liam.sh
```

Then run the live capture against the gateway URL selected by the local startup setup.

```bash
# Capture a reproducible orchestrator response.
# Select the base URL of the running gateway.
# Use the documented proposal fixture as input.
# Write the request and returned evidence to the specified directory.
python3 scripts/m4-capture-liam.py \
  --base-url http://127.0.0.1:8080 \
  --request docs/milestone4/examples/analyze-request.json \
  --output-dir docs/evidence/milestone4/liam-local
```

Inspect the recorded HTTP result, component states, model status, actual evidence, artifact identity, and report. A successful fixture test checks application behavior under its controlled inputs. The live capture establishes what the running services returned for the specified request. Nick can then capture the browser result using the same input.

The focused coverage report covers the files selected by Liam's test configuration. The team must combine its tests and measure coverage across the full API/backend scope for the course's 50% requirement. The shared CI workflow and browser system test remain team integration steps.

## Example provenance

See `examples/README.md` before reusing an example as evidence. Only the two `m3-historical-*` files reproduce the saved Milestone 3 request and response byte for byte. The `m4-*.example.json` files illustrate the new response shape for UI work. Replace them with a new capture when reporting Milestone 4 live results.
