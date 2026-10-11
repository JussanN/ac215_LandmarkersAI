# LandmarkersAI - End-to-End Pipeline

This guide explains how to set up and execute the LandmarkersAI end-to-end renovation proposal pipeline locally from the **repository root**.

---

## 1. Prerequisites & GCP Secrets

### Step 1: Configure the Service Account Key

Create a `secrets/` folder outside the repository fokder and place your Google Cloud Platform (GCP) service account JSON key inside it. Ensure that this folder is excluded from Git.
```

### Step 2: Set Environment Variables

Export your Google Cloud project configuration in your terminal session:

```bash
export GCP_PROJECT="project_id"
export GOOGLE_APPLICATION_CREDENTIALS="../secrets/YOUR_KEY.json"
```

**Note:** Adjust the credentials path to match the actual location of your service account JSON file relative to your current working directory.

---

## 2. Step-by-Step Execution Guide

Make sure your terminal is opened at the root directory of the repository (`ac215_LandmarkersAI`) before running the following commands.

### Step A: Download Raw Datasets

Sync and run the ingestion module to retrieve raw NYC Landmarks Preservation Commission (LPC) permit and building records from the Socrata API.

```bash
uv sync --project data/ingestion --locked
uv run --project data/ingestion --locked python -m data.ingestion.run_ingestion
```

### Step B: Prepare Processed Data

Sync and run the data preparation script to normalize datasets for address resolution and CatBoost model inference.

```bash
uv sync --project data/preparation --locked
uv run --project data/preparation --locked python -m data.preparation.prepare_buildings
```

### Step C: Ingest Vector Data into ChromaDB

Donwload [Title 63 rules PDF](https://www.nyc.gov/assets/lpc/downloads/pdf/Rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf) and [permit CSV file](https://data.cityofnewyork.us/Housing-Development/LPC-Permit-Application-Information/dpm2-m9mq/data_preview) in the input-datasets folder inside services/rag_service.
Sync and run the chunker script to parse the Title 63 rules PDF and permit CSV files, embedding their contents into your local ChromaDB vector store.

```bash
uv sync --project services/rag_service --locked
uv run --project services/rag_service --locked python services/rag_service/src/chunker.py
```

### Step D: Run the End-to-End Pipeline

Execute the main orchestrator script:

```bash
PYTHONPATH=. uv run --project services/pipeline_runner python services/pipeline_runner/main.py
```

## 3. Execution Order Summary

Run the steps in the following order from the repository root:

1. **Download Raw Datasets** — Retrieve the source datasets.
2. **Prepare Processed Data** — Normalize the datasets for downstream processing.
3. **Ingest Vector Data** — Populate the local ChromaDB vector store.
4. **Run the Pipeline** — Execute the end-to-end renovation proposal workflow.

