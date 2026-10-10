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
