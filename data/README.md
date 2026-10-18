# LPC data workflow

The data pipeline downloads LPC permits received from 2019 onward (the earliest
period used by this model), preserves every raw source column, adds normalized columns, and writes separate train,
validation, and test CSVs. It uses ordinary CSV files and pandas.

## Datasets

| Dataset | Purpose |
| --- | --- |
| `data/datasets/raw/lpc_permits.csv` | Complete LPC permit source snapshot |
| `data/datasets/raw/lpc_buildings.csv` | Complete LPC building source snapshot |
| `data/datasets/prepared/lpc_permits.csv` | Raw permit columns plus normalized columns |
| `data/datasets/prepared/lpc_buildings.csv` | Raw building columns plus normalized identifiers and designations |
| `data/datasets/modeling/train.csv` | Training rows |
| `data/datasets/modeling/validation.csv` | Validation rows |
| `data/datasets/modeling/test.csv` | Test rows |

The CSVs are ignored by Git. DVC tracks their contents locally through the
adjacent `.dvc` files. No cloud remote is configured or required.

## Get or refresh the data

Install the ingestion environment:

```bash
uv sync --project data/ingestion --locked
```

If the recorded dataset versions are already in the local DVC cache, restore
them with:

```bash
uv run --project data/ingestion --locked dvc checkout
```

To download a new source snapshot instead, use the one-time job. It fetches
permits whose `received_date` is on or after 2019-01-01 and the complete building
dataset needed for current property matching.

```bash
uv run --project data/ingestion --locked python -m data.ingestion.run_ingestion
uv run --project data/ingestion --locked dvc add data/datasets/raw/lpc_permits.csv
uv run --project data/ingestion --locked dvc add data/datasets/raw/lpc_buildings.csv
```

The Compose ingestion job (`docker compose --profile data-refresh run --rm
ingestion`) runs these two `dvc add` commands after a successful download.
Review and commit the changed `.dvc` pointer files along with any intentional
snapshot refresh.

Ingestion requires network access to NYC Open Data. It retries temporary HTTP
failures and leaves an existing dataset unchanged when a download fails.

## Build prepared and modeling data

Run these commands from the repository root:

```bash
uv sync --project data/preparation --locked
uv run --project data/preparation --locked python -m data.preparation.prepare_permits
uv run --project data/preparation --locked python -m data.preparation.prepare_buildings
uv run --project data/preparation --locked python -m data.preparation.build_model_dataset
```

After rebuilding, update the local DVC versions:

```bash
uv run --project data/ingestion --locked dvc add data/datasets/prepared/lpc_permits.csv
uv run --project data/ingestion --locked dvc add data/datasets/prepared/lpc_buildings.csv
uv run --project data/ingestion --locked dvc add data/datasets/modeling/train.csv
uv run --project data/ingestion --locked dvc add data/datasets/modeling/validation.csv
uv run --project data/ingestion --locked dvc add data/datasets/modeling/test.csv
```

The Compose preparation job (`docker compose --profile data-refresh run --rm
preparation`) performs the same five `dvc add` commands after preparation
succeeds. The DVC cache remains local unless the team configures a shared remote.

The default modeling cohorts are:

- `train.csv`: applications received from 2019 through 2023.
- `validation.csv`: applications received in 2024.
- `test.csv`: applications received in 2025.

The team inspected 2025 while reviewing worktype normalization. It can measure
temporal prototype performance, but it is not a fully untouched final test set.

Override any split boundary with ISO dates. Each start date is inclusive and the
next start date is exclusive; `--test-end` is also exclusive:

```bash
uv run --project data/preparation --locked python -m data.preparation.build_model_dataset \
  --train-start 2019-01-01 \
  --validation-start 2024-01-01 \
  --test-start 2025-01-01 \
  --test-end 2026-01-01
```

`feature_work_tokens` is a semicolon-delimited list of active worktype features.
Training code must split that list into separate binary indicators; the complete
string must not be treated as one categorical value. Borough, borough/block,
individual-landmark, historic-district, and scenic-landmark values are separate
features. Interior-landmark status is excluded because the live building source
cannot supply it reliably.

Commission review is rare in the current modeling data. Use class-aware metrics
such as Commission precision, recall, precision-recall AUC, and calibration rather
than relying on overall accuracy.

## Prepare one proposed application

`prepare_proposal` uses public NYC GeoSearch, prepared LPC building data, and the
same worktype feature conversion used by the modeling CSV:

```python
from data.preparation.prepare_proposal import prepare_proposal

proposal = prepare_proposal(
    "420 West 45th Street, New York, NY",
    "Replace front windows",
)
print(proposal["model_inputs"])
```

No API key or `.env` file is required. A resolved address with no local LPC
building match receives unknown designation values rather than an invented
non-landmark classification.

## Modeling environment

Modeling dependencies are kept separate from ingestion and preparation:

```bash
uv sync --project modeling --locked
```

The modeling environment contains pandas and scikit-learn. Model code should read
the three CSVs in `data/datasets/modeling`; comparable-permit retrieval remains a
separate later task.
