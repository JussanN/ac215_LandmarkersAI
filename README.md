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

## Shared prerequisites

The prerequisites in this section are required for both application setup and application runtime.

### 1. Prerequisites and GCP credentials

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

## Application setup

This section describes the configuration and assets used to build and prepare the application.

### Step A - Obtain the NYC LPC Title 63 Rules PDF

Choose one option:

- **Option 1:** Download the [Title 63 rules PDF](https://www.nyc.gov/assets/lpc/downloads/pdf/Rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf) and place it in: services/rag_service/input-datasets/

- **Option 2:** Copy the existing file from data/datasets/raw to services/rag_service/input-datasets/

### Step B: Obtain the Historical Permits/Application CSV

- **Option 1:** Download the [LPC permit CSV](https://data.cityofnewyork.us/Housing-Development/LPC-Permit-Application-Information/dpm2-m9mq/data_preview) and place it in: services/rag_service/input-datasets folder.

- **Option 2:** Run the ingestion pipeline:

```bash
docker compose --profile data-refresh build ingestion
docker compose --profile data-refresh run --rm ingestion
```
This downloads the raw permit data to: data/datasets/raw. 

Copy the resulting CSV file to: services/rag_service/input-datasets/

Rename it to: LPC_Permit_Application_Information_YYYYMMDD.csv

Use `YYYYMMDD` to represent the date of the downloaded data snapshot.

### Step C: Chunk, Embed and Ingest the RAG sources

Build the RAG indexing job and create the local ChromaDB index:

```bash
docker compose --profile rag-setup build rag-index
docker compose --profile rag-setup run --rm rag-index
```
This step reads the PDF and CSV, creates document chunks, generates Chroma embeddings, and stores them in the local Chroma database.

Verify the database:

```bash
docker compose --profile rag-setup run --rm rag-index \
  uv run --no-sync python -m tests.verify_db
```

## Run the property proposal application

Follow the instructions in this section to start and run the application.

### 3. Run the end-to-end pipeline

Build and start the services:

```bash
docker compose up -d 
```

The Orchestrator is available at <http://127.0.0.1:8080/docs>.

The orchestrator coordinates the workflow:

1. Resolves the property address.
2. Prepares model inputs.
3. Runs the pathway prediction model.
4. Sends user request to the RAG service.
5. Retrieves relevant LPC context from ChromaDB.
6. Uses Gemini to generate the final report.

### 4. Stop the services

```bash
docker compose down
```

The Chroma database remains available in its configured persistent volume unless the volume is explicitly removed.

## Model Training

To replicate model training, follow the steps below. Future milestones will have more options for retraining and versioning the model.x

## 1. Prepare the data for the model

The `preparation` service is an optional one-shot job in the `data-refresh`
profile. It does not run during a normal `docker compose up`. Run it after
ingestion to create the prepared datasets and model train, validation, and test
splits:

```bash
docker compose --profile data-refresh build preparation
docker compose --profile data-refresh run --rm preparation
```

## 2. Train the model

The `model-training` service is an optional one-shot job in the `training`
profile. Run it after preparation when you intend to retrain the pathway model
and update the generated artifacts:

```bash
docker compose --profile training build model-training
docker compose --profile training run --rm model-training
```
