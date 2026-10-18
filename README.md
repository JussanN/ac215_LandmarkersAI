# LandmarkersAI

LandmarkersAI is an AC215 course project for estimating whether proposed work
on a New York City landmark is likely to receive staff or Commission review.

The active prototype contains these independent components:

- `data/ingestion`: downloads complete LPC permit and building CSVs.
- `data/normalization`: contains reusable identifier, designation, date,
  review-label, and worktype rules.
- `data/preparation`: builds prepared and modeling CSVs and prepares proposal
  inputs.
- `services/property_resolver`: resolves NYC addresses with public GeoSearch.
- `modeling`: contains the separate environment for model training.
- `services/rag_service`: teammate-owned retrieval work with its own environment.

See [data/README.md](data/README.md) for the current data workflow and modeling
dataset contract. See [services/rag_service/README.md](services/rag_service/README.md) 
for the current RAG system. Each independently managed component has its own `pyproject.toml`
and `uv.lock`; the repository is not a uv workspace.

## End-to-End Containerized Pipeline

This guide explains how to set up and run the LandmarkersAI renovation proposal Containerized pipeline locally.

Run all commands from the repository root:

```text
ac215_LandmarkersAI/
```

## 1. Prerequisites and GCP credentials

Create a `secrets/` folder outside the repository and place the Google Cloud service-account key inside it:

```text
parent-folder/
├── secrets/
│   └── llm-service-account.json
└── ac215_LandmarkersAI/
```

Do not commit the `secrets/` folder or the JSON key to Git.

Create a `.env` file in the repository root:

```env
GCP_PROJECT=your-gcp-project-id
```

The Docker Compose file should mount the credentials inside the container at:

```text
/secrets/llm-service-account.json
```

## 2. Prepare the pipeline

### Step A: Download the modeling datasets

Install the ingestion environment and download the raw LPC permit and building data:

```bash
uv sync --project data/ingestion --locked
uv run --project data/ingestion --locked \
  python -m data.ingestion.run_ingestion
```

### Step B: Prepare the modeling data

Prepare the building data used by address lookup and model inference:

```bash
uv sync --project data/preparation --locked
uv run --project data/preparation --locked \
  python -m data.preparation.prepare_buildings
```

### Step C: Add and index the RAG sources

Create the RAG input directory if it does not exist:

```bash
mkdir -p services/rag_service/input-datasets
```

Download these two files and place them in that directory:

- [Title 63 rules PDF](https://www.nyc.gov/assets/lpc/downloads/pdf/Rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf)
- [LPC permit CSV](https://data.cityofnewyork.us/Housing-Development/LPC-Permit-Application-Information/dpm2-m9mq/data_preview)

The filenames must match the files expected by `src/chunker.py`.

Install the RAG environment and build the local ChromaDB index:

```bash
uv sync --project services/rag_service --locked
uv run --directory services/rag_service --locked \
  python -m src.chunker
```

This step reads the PDF and CSV, creates document chunks, generates Chroma embeddings, and stores them in the local Chroma database.

Verify the database:

```bash
uv run --directory services/rag_service --locked \
  python -m tests.verify_db
```

## 3. Run the end-to-end pipeline

Build and start the services:

```bash
docker compose up -d --build
```

Start the Orchestrator and run it:

```bash
docker compose run orchestrator bash
python -m services.orchestrator.app
```

The orchestrator coordinates the workflow:

1. Resolves the property address.
2. Prepares model inputs.
3. Runs the pathway prediction model.
4. Sends user request to the RAG service.
5. Retrieves relevant LPC context from ChromaDB.
6. Uses Gemini to generate the final report.

## 4. Stop the services

```bash
docker compose down
```

The Chroma database remains available in its configured persistent volume unless the volume is explicitly removed.
