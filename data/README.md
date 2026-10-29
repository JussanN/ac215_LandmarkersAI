# LPC data pipeline

## Workflow

This pipeline builds the data used by the LPC review-pathway prototype. It downloads public LPC data, keeps the original records, adds cleaned fields, and creates separate data files for model training, validation, and testing.

```text
NYC Open Data
    ↓
raw permit and building CSV files
    ↓
cleaning and standardization
    ↓
prepared CSV files and model-ready time splits
```

Current pipeline CSVs live in GCS and are mounted into the dedicated batch
container with GCS FUSE. Pipeline code still uses ordinary local paths and
pandas; it does not call a GCS SDK.

## Data sources and downloads

| Source | NYC Open Data ID | Why it is needed | Raw file |
| --- | --- | --- | --- |
| LPC Permit Applications | `dpm2-m9mq` | application details, work descriptions, dates, docket IDs, and the source for review labels | `data/datasets/raw/lpc_permits.csv` |
| LPC Buildings | `gpmc-yuvp` | landmark and designation information for property features and proposal preparation | `data/datasets/raw/lpc_buildings.csv` |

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
| `data/datasets/rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf` | Official LPC Rules source for RAG |


`data.ingestion.run_ingestion` downloads both files to temporary staging files. It only replaces the current raw files after both downloads finish successfully. Downloads use 50,000-row pages, a stable Socrata row-ID order, and retry temporary connection and server errors up to three times.

The permit download includes permits received on or after January 1, 2019. This is an initial design decision to have enough data to train and test the model without consuming the entire historical record. Future work will test multiple time horizons to minimum storage and maximum model performance.

The buildings download includes the full source dataset. The checked snapshot has 88,013 permit rows and 38,105 building rows. Those numbers will likley change when the source is refreshed and therefore DVC is also used to track changes to the building data.

## Cleaning and prepared data

`data/preparation/prepare_permits.py` adds cleaned columns to permit records without changing or dropping original source columns. Added fields include normalized borough/block/lot values, parsed dates, designation details, review labels, and work description fields.

`data/preparation/prepare_buildings.py` adds cleaned identifiers and landmark/designation summaries to building records. It groups records by BBL (Borough–Block–Lot, New York City’s standard property ID) so that a property gets a combined designation summary. For example, if records for one BBL indicate both an individual landmark and a historic-district relationship, the prepared output can consistently show:
- is_individual_landmark = True
- is_historic_district = True

`data/preparation/build_model_dataset.py` filters prepared permits and writes files for the model:

| File | Received-date period | Checked rows / Commission rows |
| --- | --- | ---: |
| `data/datasets/modeling/train.csv` | 2019 through 2023 | 34,007 / 490 |
| `data/datasets/modeling/validation.csv` | 2024 | 6,588 / 102 |
| `data/datasets/modeling/test.csv` | 2025 | 7,054 / 142 |

The script leaves out rows with bad dates, missing or repeated dockets, missing approved labels, non-permit decisions, non-physical work labels (administrative), or invalid borough/block data. It also leaves out decisions that happened after the next time period began. These rules prevent the same application from appearing in more than one split and prevent training on information that would not have been available at prediction time.

The model receives work-type features, borough, block, and three landmark designation flags (indiidual, historic district, scenic). It does not use the fourth designation, interior landmark, because the live building data cannot provide it reliably.

## How work descriptions are handled

`data/normalization/worktypes` turns the applicant's work description into model features. It uses a versioned set of matching rules in `taxonomy.json` and `modifiers.json`.

In plain terms, it:

- cleans and standardizes the text
- keeps known full phrases together
- splits lists only when each part can be categorized safely
- matches work types and details such as modifiers
- marks text as unknown or ambiguous when the rules cannot explain it

For example, `work_feature_tokens()` produces a semicolon-separated list of active features, such as `work_windows_doors` and `unknown_worktype_present`. The dataset builder saves this list in `feature_work_tokens`. Later, the training code turns each token into its own yes/no column. Paperwork-only (administrative) phrases are not treated as physical work.

This is a careful rule-based system, not a language model. It may miss new wording, struggle when several work items have different qualifiers, and cannot fully understand natural language meaning. In the checked model data, the share of rows with unknown work-type text stayed roughly flat, from 17.0% to 18.7% annually during 2019–2025. The repository therefore does not prove that free-form sentences are increasing. It does show that unresolved work text matters: 18.0% of both the 2024 validation data and 2025 development-test data include `unknown_worktype_present`.

Because of large percentage of unknown designations, future milestones will include improving the categorization of work types or explore other models. Fine-tuning an LLM has been suggested for classifying LPC pathway and will also be considered.

## Storage and versioning

Current data live at `gs://ac215-landmarkersai-data/datasets/`, split
between `raw`, `prepared`, and `modeling`. The bucket is mounted at
`/mnt/gcs_data` inside the data runner, then its `datasets` prefix is
bind-mounted to `/app/data/datasets`. The CSVs remain ignored by Git.

DVC tracks each dataset through a nearby `.dvc` pointer file. Immutable DVC
objects are stored separately at `gs://ac215-landmarkersai-data/dvc-store`;
the live GCS prefix is never the reproducibility reference. The runner stages
the Git-owned pointers temporarily during a snapshot so they cannot remain in
the live prefix.

## Running the data jobs with Docker

The normal GCS-backed release workflow is explicit. Each developer first signs
in with their own Google account, once per local machine:

```sh
gcloud auth application-default login
```

This creates the user ADC file at
`~/.config/gcloud/application_default_credentials.json`, which
Compose mounts this file read-only into the runner. Grant each user an IAM role
on the bucket that can list, read, create, update, and delete objects (for
example, Storage Object Admin when that level of access is appropriate). Then
run these commands from the repository root:

```bash
docker compose --profile data-refresh run --rm --build runner /bin/sh
docker compose --profile data-refresh run --rm --build runner data-command ingest
docker compose --profile data-refresh run --rm --build runner data-command ingest-rules
docker compose --profile data-refresh run --rm --build runner data-command prepare
docker compose --profile data-refresh run --rm --build runner data-command snapshot
docker compose --profile data-refresh run --rm --build runner data-command status
docker compose --profile data-refresh run --rm --build runner data-command refresh
```

`refresh` runs ingestion, preparation, and snapshot together in an authenticated
GCS-mounted container. Snapshot adds and pushes the seven declared CSVs plus
the LPC Rules PDF and
copies updated pointers back to the checkout. It does not commit or tag Git;
afterward, commit the pointers and create an annotated `data-...` tag. Never
run `dvc checkout` against the live mounted path; restore historical data in an
isolated workspace instead.

`ingest-rules` downloads the official LPC Rules PDF to
`gs://ac215-landmarkersai-data/datasets/rag/lpc_rules/`. The PDF is also a DVC
output; the first `snapshot` creates its `.dvc` pointer automatically.

Check the results with:

```bash
ls -lh data/datasets/raw data/datasets/prepared data/datasets/modeling
dvc status
```

IMPORTANT: These data commands are one-off jobs and do not run during normal
`docker compose up`. The serving containers consume already approved data and
model versions; they do not refresh or mutate the pipeline outputs.
