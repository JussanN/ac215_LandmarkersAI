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

The current pipeline uses local CSV files and pandas. It does not currently use a cloud data warehouse or cloud processing service.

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

Data files are stored locally in `data/datasets/raw`, `data/datasets/prepared`, and `data/datasets/modeling`. The CSV files are ignored by Git as indicated in the gitignore file.

DVC tracks each dataset through a nearby `.dvc` pointer file. The pointer records the file path, MD5 checksum, and size. It only provides metadata, not the dataset itself. To restore a dataset, the actual CSV or the relevant DVC cache/remote must be available. The checked `.dvc/config` has no configured remote. There is no GCS mount, GCS bucket, or cloud DVC remote in this repository today, but it is planned for future milestones. See 'Planned GCS move' section below.

## Running the data jobs with Docker

Run these commands from the repository root:

```bash
docker compose --profile data-refresh build ingestion preparation
docker compose --profile data-refresh run --rm ingestion
docker compose --profile data-refresh run --rm preparation
```

Run ingestion first because preparation needs the raw files. Both jobs can write to `data/datasets` and update DVC pointers after a successful run. Ingestion needs internet access to NYC Open Data. Neither data job needs environment variables.

Check the results with:

```bash
ls -lh data/datasets/raw data/datasets/prepared data/datasets/modeling
dvc status
```

IMPORTANT: The `ingestion` and `preparation` services are optional jobs in the `data-refresh` profile, so they do not run during normal `docker compose up`. The separate `model-training` job is in the `training` profile. Model training is also optionl. See MODEL_REPORT.md for more information.

## Planned GCP move

Moving data storage and processing to GCP is a future plan, not a current feature. The current system is local CSV files, pandas, and DVC metadata. Any move will keep the current version behavior and the same data cleaning rules for the CatBoost model.

![alt text](../data/gcs_image.png)