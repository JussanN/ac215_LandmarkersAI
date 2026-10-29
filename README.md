# LandmarkersAI

LandmarkersAI is an AC215 course project for estimating whether proposed work
on a New York City landmark is likely to receive staff or Commission review.

The active prototype contains these independent components:

- `data/ingestion`: downloads complete LPC permit and building CSVs.
- `data/normalization`: contains reusable identifier, designation, date, review-label, and worktype rules.
- `data/preparation`: builds prepared and modeling CSVs and prepares proposal inputs.
- `services/property_resolver`: resolves NYC addresses with public GeoSearch.
- `modeling`: contains the separate environment for model training.
- `services/rag_service`: teammate-owned retrieval work with its own environment.
- `services/orchestrator`: Contains the orchestration service, which coordinates property resolution, model prediction, RAG retrieval, and final report generation.
- `services/ui`: front-end with placeholder values

See [data/README.md](data/README.md) for the current data workflow and modeling dataset contract. See [services/rag_service/README.md](services/rag_service/README.md) for the current RAG system. Each independently managed component has its own `pyproject.toml` and `uv.lock`; the repository is not a uv workspace.

## Data pipeline and release runner

The LPC batch pipeline is separate from normal application startup. Its current
CSV outputs live in the private GCS bucket `gs://ac215-landmarkersai-data/datasets/`. Immutable DVC objects live
at `gs://ac215-landmarkersai-data/dvc-store`. A dedicated Docker runner mounts the live prefix with GCS FUSE at `/app/data/datasets`, so the Python pipeline uses ordinary filesystem paths.

The runner uses each developer's Google user Application Default Credentials (ADC), not a data service-account key. Before using it on a machine, sign in once with the Google account that has the required bucket permissions:

```sh
gcloud auth application-default login
```

This creates `~/.config/gcloud/application_default_credentials.json`. Compose mounts that file read-only into the runner; do not commit or share it. Users performing refreshes need permission to list, read, create, update, and delete bucket
objects (for example, the bucket-level Storage Object Admin role when appropriate).

From the repository root, use the explicit release commands:

```sh
docker compose --profile data-refresh run --rm --build runner data-command ingest
docker compose --profile data-refresh run --rm --build runner data-command ingest-rules
docker compose --profile data-refresh run --rm --build runner data-command prepare
docker compose --profile data-refresh run --rm --build runner data-command snapshot
docker compose --profile data-refresh run --rm --build runner data-command status
docker compose --profile data-refresh run --rm --build runner data-command refresh
```

`refresh` is the usual release path. `snapshot` copies updated `.dvc` pointers back to the checkout but deliberately does not create a Git commit or tag. After reviewing the change, commit it and create an annotated `data-YYYY-MM-DD`
tag. Do not run `dvc checkout` against the mounted live dataset directory; restore historical data in an isolated checkout instead.

`ingest-rules` downloads the official LPC Rules PDF to
`gs://ac215-landmarkersai-data/datasets/rag/lpc_rules/`. It is the eighth DVC
output and is included in `snapshot`; its first snapshot creates the tracked
`.dvc` pointer automatically.

## End-to-End Containerized Pipeline

This guide explains how to set up and run the LandmarkersAI renovation proposal Containerized pipeline locally.

Run all commands from the repository root:

```text
ac215_LandmarkersAI/
```

## 1. Shared prerequisites

The prerequisites in this section are required for both application setup and application runtime.

### Prerequisites and LLM credentials

The RAG service still requires its own Google Cloud service-account key for LLM
access. Create a `secrets/` folder outside the repository and place that key
inside it:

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

## Running the application

Do not use application startup as a data-refresh mechanism. Refresh and approve
data explicitly with the data-runner `refresh` command before starting services. The
legacy `make run` target is not the data-release workflow; use the steps below
when you need to control application setup or diagnosis.

## 2. Application setup

This section describes the configuration and assets used to build and prepare the application.

### Step A: Refresh approved LPC data

The data release runner is intentionally separate from application startup.
Run the complete GCS-backed refresh only when approving new data:

```bash
docker compose --profile data-refresh run --rm --build runner data-command refresh
```

To examine the authenticated mount without changing data:

```bash
docker compose --profile data-refresh run --rm --build runner /bin/sh
```

### Step B - Extract the Historical Permits CSV

Extract lpc_permits.zip inside: services/rag_service/input-datasets/

This creates the required file: services/rag_service/input-datasets/lpc_permits.csv

### Step C: Chunk, Embed and Ingest the RAG sources

Build the RAG indexing job and create the local ChromaDB index:

```bash
docker compose --profile rag-setup run --rm --build rag-index
```

This step reads the PDF and CSV, creates document chunks, generates Chroma embeddings, and stores them in the local Chroma database.

Verify the database:

```bash
docker compose --profile rag-setup run --rm rag-index \
  uv run --no-sync python -m tests.verify_db
```

## 3. Run the property proposal application

Follow the instructions in this section to start and run the application.

### Step A: Run the end-to-end pipeline

Build and start the services:

```bash
docker compose up -d
```

The Orchestrator is available at <http://127.0.0.1:8080/docs>.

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

The front-end is available at <http://127.0.0.1:8081/>.

### Step B: Stop the services

```bash
docker compose down
```

The Chroma database remains available in its configured persistent volume unless the volume is explicitly removed.

## Model Training

The `model-training` service is an optional one-shot job in the `training` profile. Run it after preparation when you intend to retrain the pathway model and update the generated artifacts:

```bash
docker compose --profile training build model-training
docker compose --profile training run --rm model-training
```
