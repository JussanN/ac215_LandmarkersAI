# LandmarkersAI

LandmarkersAI is an AC215 course project for estimating whether proposed work
on a New York City landmark is likely to receive staff or Commission review.

The active prototype contains these independent components:

- `data/ingestion`: downloads complete LPC permit and building CSVs (Add in Milestone 3: Data versioning and GCS bucket).
- `data/normalization`: contains reusable identifier, designation, date, review-label, and worktype rules.
- `data/preparation`: builds shared prepared CSVs and prepares proposal inputs. The Vertex ML workflow processes those prepared files into temporal training splits and publishes a manifest-backed dataset to GCS.
- `services/property_resolver`: resolves NYC addresses with public GeoSearch.
- `modeling`: contains the separate environment for model training (Added in Milestone 3:  W&B experiment tracking).
- `ml_workflow`: contains the Vertex AI Pipeline code for data preparation, preprocessing, and model training. 
- `model-deploy`: registers the trained model, creates a Vertex AI endpoint, and tests model predictions. 
- `services/rag_service`: retrieval service with its own environment (Added in Milestone 3: ChromaDB/RAG endpoint).
- `services/orchestrator`: orchestration service that coordinates property resolution, model prediction, RAG retrieval, and final report generation. (Added in Milestone 3: Orchestration through Endpoint/API calls).
- `services/ui`: front-end with placeholder values


## Milestone 3 work

Milestone 3 integrates the model into a running system and adds the main MLOps components:

- Data versioning with DVC and GCS.
- Improved ChromaDB/RAG retrieval.
- Vertex AI Pipeline for data preparation, training, and evaluation.
- W&B experiment tracking.
- Vertex AI model deployment and Model prediction endpoint.
- End-to-end orchestration through API calls.

The main Orchestration flow is:

```text
Address and proposed work
        -> proposal preparation and Property Solver endpoint
        -> Vertex AI model endpoint
        -> ChromaDB/RAG endpoint
        -> LLM Gemini API 
        -> final report
```

For more detail, see the component documentation:

- [Data versioning and workflow](data/README.md)
- [RAG service](services/rag_service/README.md)
- [Vertex ML workflow and W&B tracking](ml-workflow/README.md)
- [Model deployment](model-deploy/README.md)
- [Orchestrator](services/orchestrator/README.md)

See [Milestone 3 evidence](docs/evidence_presentation.pdf) for screenshots of the GCS bucket, RAG service, pipeline, W&B tracking, model deployment, endpoint calls, and orchestration. You can also find the [full Orchestrator evidence here](docs/evidence/milestone3/orchestrator-17-king.md), along with the other evidence files in the [docs](docs/) directory.

