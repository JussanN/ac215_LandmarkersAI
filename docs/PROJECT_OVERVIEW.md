# LandmarkersAI project overview of data, modeling, artifacts, and the property resolver service

This describes the data, property resolver, and review-pathway model as they work
today. The RAG service is outside the scope of this document. Run the commands
below from the repository root.

## How the pieces fit together

```text
NYC LPC Open Data
    -> raw permit and building CSVs
    -> prepared CSVs with normalized fields
    -> separate train, validation, and test CSVs
    -> trained review-pathway model

New address + proposed work
    -> NYC GeoSearch + prepared LPC buildings + worktype normalization
    -> six model inputs
    -> Commission-review probability
```

There is a separate `pyproject.toml` and `uv.lock` for ingestion, preparation,
the property resolver, and modeling. Each can have its own dependencies. The
project currently uses local CSVs and a local DVC cache.

## 1. Download and version the source data

`data/ingestion` downloads the complete LPC permit and building datasets from
NYC Open Data. The source API addresses are
`https://data.cityofnewyork.us/resource/dpm2-m9mq.json` for permits and
`https://data.cityofnewyork.us/resource/gpmc-yuvp.json` for buildings. The code
is in `data/ingestion/run_ingestion.py`,
`ingest_permits.py`, `ingest_buildings.py`, and `socrata_client.py`.

The downloads become `data/datasets/raw/lpc_permits.csv` and
`data/datasets/raw/lpc_buildings.csv`. They keep the source rows and columns,
including older records. Ingestion does not decide which records can train a
model.

```bash
uv sync --project data/ingestion --locked
uv run --project data/ingestion --locked python -m data.ingestion.run_ingestion
```

DVC records dataset versions in the adjacent `.csv.dvc` files. If the matching
files are in the local DVC cache, `dvc checkout` restores them. There is no
configured cloud remote, so another computer also needs a copy of the data or
the DVC cache. See `data/README.md` for the `dvc add` and checkout commands.

## 2. Prepare readable data and modeling sets

`data/preparation` reads the raw CSVs and writes complete prepared CSVs. The
prepared permit file keeps each source row and adds normalized borough, block,
lot, dates, landmark designations, worktype labels, and a review label derived
from `regulation_type`. The prepared building file adds normalized identifiers
and landmark designation fields. The normalization rules live in
`data/normalization`; the scripts that apply them live in `data/preparation`.

The outputs are `data/datasets/prepared/lpc_permits.csv` and
`data/datasets/prepared/lpc_buildings.csv`. These are the best files for people
to inspect the full data and check normalization quality. Unrecognized work text
remains visible in the prepared permit CSV.

```bash
uv sync --project data/preparation --locked
uv run --project data/preparation --locked python -m data.preparation.prepare_permits
uv run --project data/preparation --locked python -m data.preparation.prepare_buildings
uv run --project data/preparation --locked python -m data.preparation.build_model_dataset
```

`build_model_dataset.py` selects eligible applications and writes three smaller
files in `data/datasets/modeling`: `train.csv` (2019–2023), `validation.csv`
(2024), and `test.csv` (2025). Its command accepts `--train-start`,
`--validation-start`, `--test-start`, and `--test-end` if the team wants different
date boundaries. It excludes records without an approved review label, usable
physical work label, valid location, or a decision known by the split cutoff.
The original raw and prepared files remain available for other analysis.

## 3. Look up existing permits and buildings

`data/query` contains small Python functions that load CSVs and return matching
rows as pandas DataFrames. `data/query/permits.py` searches raw permits by exact
borough, block, or address. `data/query/buildings.py` searches prepared
buildings by BBL or borough/block/lot. To see examples, run:

```bash
uv run --project data/preparation --locked python -m data.query.demo_queries
```

These are local, exact-match queries. They do not yet rank similar proposals,
filter comparable permits by date, use a database, or expose a permit-search
API. Because permit queries read the raw CSV, callers must use the raw source
values when filtering them; the prepared permit CSV is the right starting point
for a future agent-facing search that uses normalized values.

## 4. Resolve a new property and prepare a proposal

`services/property_resolver` is a FastAPI service that calls NYC GeoSearch. It
requires no API key. `POST /resolve` accepts an address and returns the matched
address, borough, block, lot, BBL, and coordinates when available. `GET /health`
checks that the service is running. The endpoint is in
`services/property_resolver/app.py`; GeoSearch parsing is in `geosearch.py`.

```bash
uv sync --project services/property_resolver --locked
uv run --project services/property_resolver --locked uvicorn services.property_resolver.app:app --app-dir .
```

`data/preparation/prepare_proposal.py` provides the local Python function
`prepare_proposal(address, proposed_work)`. It resolves the address, looks for
the property in the prepared LPC building CSV, normalizes the proposed work,
and returns property details, lookup details, and `model_inputs`. Its building
lookup tries BBL first, then borough/block/lot. A missing building match gives
unknown designation values, not an assumed non-landmark status.

The helper currently calls the GeoSearch Python code directly. It does not call
the Property Resolver HTTP endpoint, even though both use the same resolution
logic. A separately deployed agent will need to choose and wire one of those
paths.

## 5. Train and use the review-pathway model

`modeling` compares a logistic baseline with two CatBoost models. The selected
prototype, `prototype-2025-v1`, is the smaller 34-feature CatBoost model with
sigmoid probability calibration. It was chosen using 2024 validation results.
The 2025 data were used for development testing and are not a fresh final
holdout. The saved model is in
`artifacts/models/lpc_pathway/prototype-2025-v1`.

The model uses six inputs prepared from the proposed work and property:
worktype tokens, borough, borough/block, and flags for individual landmark,
historic district, and scenic landmark. It returns a
`commission_probability`. The default `BALANCED` threshold also turns that
probability into `STAFF` or `COMMISSION_RISK`. This is a screening result, not
a decision about legal compliance.

```bash
uv sync --project modeling --locked
uv run --project modeling --locked python -m modeling.train_pathway_model all
```

Training is only needed to rebuild the model. `modeling/predictor.py` can load
the existing bundle and score one set of `model_inputs` now. The prediction
command and Python example are in `modeling/README.md`. Its comparison and
quality-check tables are in `artifacts/model_evaluation`.

## Work left for agent use or deployment

1. Add a small agent function that accepts an address and proposed work, calls
   `prepare_proposal`, and passes its `model_inputs` to `PathwayPredictor`.
   Load the predictor once when the agent starts.
2. Decide how the agent will use address resolution. If the Property Resolver
   runs as its own service, have the agent call `POST /resolve` and adapt
   `prepare_proposal` to accept that resolved property. If everything runs in
   one process, the existing Python helper is enough for the prototype.
3. Ship the selected model bundle and the prepared building CSV with the agent
   runtime, along with the preparation and modeling dependencies. Add a clear
   error when GeoSearch, the building CSV, or the model bundle is unavailable.
4. Build comparable-permit search from the prepared permit CSV. Start with
   normalized property and worktype filters plus dates; add similarity ranking
   only after the team agrees on what counts as a useful comparison. A database
   or search API is optional until local CSV queries are too slow or several
   services need the same data.
5. Test the complete path with a real address and proposed work. Confirm the
   agent receives property context and the same six model inputs expected by
   the saved predictor. Test cases with no building match and failed address
   resolution too.

There is currently one HTTP service, the Property Resolver. There is no model
prediction endpoint, comparable-permit endpoint, or agent integration in this
part of the repository. The model can be called from Python today, so a separate
model service is not required for the first agent prototype.
