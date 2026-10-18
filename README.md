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
dataset contract. Each independently managed component has its own `pyproject.toml`
and `uv.lock`; the repository is not a uv workspace.

## Docker workflow

Docker has two intentionally separate jobs here. Normal startup is fast and uses
the files already on disk; it never downloads source data or retrains CatBoost:

```bash
docker compose up --build
```

This starts the existing RAG and pipeline services. The data and model commands
below are one-time jobs, so Docker removes their containers after they finish but
leaves their outputs in the mounted repository directories:

```bash
# Fetch the 2019+ permit snapshot and update DVC pointers.
docker compose --profile data-refresh run --rm ingestion

# Normalize data, create temporal model splits, and update DVC pointers.
docker compose --profile data-refresh run --rm preparation

# Optional: retrain using the existing model configuration.
docker compose --profile training run --rm model-training

```

On a new machine, first obtain the approved raw/prepared/modeling CSV snapshots
and model bundle from the team's shared artifact/DVC storage, then run `docker
compose up --build`. If those files are unavailable, run the two data jobs in
order before using the pipeline.

`model-training` is optional and uses the existing `pathway_model_config.json`.
It writes to the model location configured there, so do not run it unless you
intend to retrain the saved prototype.
