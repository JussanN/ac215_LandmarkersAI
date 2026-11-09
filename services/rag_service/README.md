# LandmarkersAI RAG Service

The RAG service retrieves relevant NYC Landmarks Preservation Commission (LPC) information from ChromaDB and uses Gemini to generate a grounded response.

Run the commands in this guide from the repository root.

## Folder structure

```text
services/rag_service/
├── src/       # Application code
├── eval/      # Evaluation code
├── tests/     # Testing utilities
├── input-datasets/
└── chroma_db/ # Local ChromaDB storage
```

## Source files

### `src/` — application code

- **`config.py`**: Defines global paths, environment variables, model settings, and RAG configuration.
- **`app.py`**: Provides the RAG service API used by the end-to-end orchestrator.
- **`chunker.py`**: Reads the LPC rules PDF and permit CSV, splits the text recursively into chunks, and stores the chunks in ChromaDB.
- **`agent.py`**: Main RAG agent. It uses retrieved context to generate the final response.
- **`vector_db.py`**: Provides helper functions for connecting to ChromaDB and retrieving documents.

When no custom embedding function is specified, ChromaDB uses the local Sentence Transformers model `all-MiniLM-L6-v2`.

### `eval/` — evaluation only

- **`eval_outputs.py`**: Evaluates Gemini responses against `benchmark.json` using an LLM judge. It writes the results to `eval_outputs.json`.
- **`eval_query_rag.py`**: Compares three outputs:
  1. A baseline using only the user prompt.
  2. A baseline using the user prompt and additional instructions.
  3. The LandmarkersAI response using system instructions and retrieved RAG context.

### `tests/` — testing only

- **`test_loader.py`**: Checks whether the PDF and CSV files can be loaded.
- **`verify_db.py`**: Checks whether the ChromaDB collection contains the expected PDF and permit data and supports similarity search.

## 1. Prerequisites and GCP credentials

Create a `secrets/` folder outside the repository and place the Google Cloud service-account key inside it:

```text
parent-folder/
├── secrets/
│   └── llm-service-account.json
└── ac215_LandmarkersAI/
```

Do not commit the `secrets/` folder or the JSON key to Git.

From Git Bash, export the required environment variables:

```bash
export GCP_PROJECT="your-gcp-project-id"
export GOOGLE_APPLICATION_CREDENTIALS="../secrets/llm-service-account.json"
```

Adjust the credentials path if your secrets folder is in a different location.

## 2. Add the RAG source files

Create the input directory if it does not exist:

```bash
mkdir -p services/rag_service/input-datasets
```

Download and place the following files in `services/rag_service/input-datasets/`:

- [Title 63 rules PDF](https://www.nyc.gov/assets/lpc/downloads/pdf/Rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf)
- [LPC permit CSV](https://data.cityofnewyork.us/Housing-Development/LPC-Permit-Application-Information/dpm2-m9mq/data_preview)

The permit CSV filename may contain a download date. The chunker supports the expected permit filename pattern configured in the project.

## 3. Build the ChromaDB index

Install the locked RAG dependencies:

```bash
uv sync --project services/rag_service --locked
```

Run the chunker:

```bash
uv run --directory services/rag_service --locked \
  python -m src.chunker
```

This reads the PDF and CSV, creates text chunks, generates embeddings with ChromaDB’s default embedding model, and stores the results in the `nyc_landmarks` collection.

## 4. Test the RAG inputs and database

Test whether the source files can be loaded:

```bash
uv run --directory services/rag_service --locked \
  python -m tests.test_loader
```

Verify ChromaDB ingestion and similarity search:

```bash
uv run --directory services/rag_service --locked \
  python -m tests.verify_db
```

## 5. Run the evaluations

Evaluate generated responses against the benchmark:

```bash
uv run --directory services/rag_service --locked \
  python -m eval.eval_outputs
```

Compare the baseline and RAG-based responses:

```bash
uv run --directory services/rag_service --locked \
  python -m eval.eval_query_rag
```

The evaluation scripts require valid GCP credentials and access to the configured Gemini model.
