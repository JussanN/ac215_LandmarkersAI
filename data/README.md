# LPC data: local ingestion and DVC versioning

Sources on NYC Open Data:

- [LPC Permit Application Information (`dpm2-m9mq`)](https://data.cityofnewyork.us/resource/dpm2-m9mq.json)
- [Individual Landmark and Historic District Building Database (`gpmc-yuvp`)](https://data.cityofnewyork.us/resource/gpmc-yuvp.json)

Phase 1 retrieves both complete datasets with Socrata `$limit`/`$offset`
pagination (50,000 rows per page, ordered by Socrata row ID). All returned
source columns are preserved. The API fields for block, lot, and borough
are `block`, `lot`, and `borough` in both datasets; the permit address
field is `address` (buildings use `des_addres`).

Only permit `received_date` is converted with
`pd.to_datetime(..., errors="coerce")`. Records with dates before
`2024-08-01` are retained, including all of July 2024. Missing or unparseable
dates are counted and excluded by that filter. Source/filtered counts and
output paths are printed. Building values, including geometry, remain
unchanged. No normalization, deduplication, joins, or infrastructure is added.

## Setup

`data/ingestion` is an independent `uv` project with its own `pyproject.toml`,
`uv.lock`, Python 3.12 pin, and local virtual environment. From the repository
root, install its locked dependencies and activate that environment:

```bash
uv sync --project data/ingestion --locked
source data/ingestion/.venv/bin/activate
```

The ingestion dependencies are `requests`, `pandas`, and `pyarrow`. Phase 2
adds `dvc` for local dataset versioning. `pytest` is
in the development group, installed by default. For a deployment environment,
use `uv sync --project data/ingestion --locked --no-dev`.

## Run ingestion

From the repository root with that environment active:

```bash
python -m data.ingestion.run_ingestion
```

Alternatively, from the repository root without activating the environment:

```bash
uv run --project data/ingestion --locked python -m data.ingestion.run_ingestion
```

Keep the working directory at the repository root: the module imports and
output paths use that layout.

Network access to NYC Open Data is required. The output directory is created
automatically and each run overwrites these local files:

```text
data/datasets/raw/lpc_permits.parquet
data/datasets/raw/lpc_buildings.parquet
```

Validation rejects empty datasets and missing required fields, checks the
retained permit dates, and verifies the output files exist. HTTP failures
raise exceptions. Each page is attempted up to three times for temporary
HTTP 500/502/503/504 errors, timeouts, or connection failures, with 2- and
4-second waits between attempts. Other HTTP errors fail immediately. Progress
and retries are printed. A failed download leaves the existing output for that
dataset intact. Parquet files are ignored by Git.

## Run tests

From the repository root with the same environment active:

```bash
pytest data/tests
```

Or, without activating the environment:

```bash
uv run --project data/ingestion --locked pytest data/tests
```

Tests use small mocked API responses and temporary Parquet files; they never
download the NYC datasets.

## Phase 2: local DVC only

One DVC repository at the Git root tracks exactly the two raw Parquet files
through `data/datasets/raw/lpc_permits.parquet.dvc` and
`data/datasets/raw/lpc_buildings.parquet.dvc`. Git stores code and DVC
metadata; DVC records dataset versions; the local `.dvc/cache` stores dataset
contents for this development environment. Raw Parquet files, the local cache,
temporary DVC files, and `.dvc/config.local` are Git-ignored. Do not commit raw
Parquet files directly to Git. There is no `dvc.yaml` pipeline.

```text
NYC Open Data → Python ingestion → Raw Parquet → Local DVC → Local DVC cache
```

No remote is configured or required. Phase 2 needs no cloud credentials or
bucket configuration. After initial ingestion, tracking, status, and restoration
work offline using the local cache.

Run the commands below from the repository root after the setup above.

### Generate raw datasets

```bash
python -m data.ingestion.run_ingestion
```

### Track or update dataset versions

```bash
dvc add data/datasets/raw/lpc_permits.parquet
dvc add data/datasets/raw/lpc_buildings.parquet
```

Commit the changed `.dvc` files with the relevant code/documentation through
your normal Git workflow. Live ingestion downloads current source data, which
may differ from a previous version.

### Check status

```bash
dvc status
```

### Restore from local cache

```bash
dvc checkout
```

This restores missing working files to the versions recorded in the current
`.dvc` metadata, using the local cache. After switching Git versions, use the
same command to restore that version if its contents are already cached.
A fresh clone includes metadata but no cached datasets; run ingestion and
`dvc add` to populate its local cache. Only locally cached versions can be
restored. See the [DVC checkout documentation](https://doc.dvc.org/command-reference/checkout).

## Future Production Phase: Shared DVC Remote on GCS

This is a future production/team-sharing plan, not part of local Phase 2:

```text
Developer / CI DVC → Private GCS DVC remote ← Teammate / pipeline DVC
```

1. Create a private bucket dedicated to DVC artifacts, inaccessible to application end users.
2. Install `dvc-gs` and configure that bucket as the shared DVC remote.
3. Control access through Google Cloud IAM. Developers use Application Default
   Credentials; automated cloud workloads use a dedicated service account or
   workload identity. Never commit credentials.
4. Test `dvc push` and `dvc pull`, and confirm another teammate can restore the
   exact same dataset version using the corresponding Git/DVC metadata.
