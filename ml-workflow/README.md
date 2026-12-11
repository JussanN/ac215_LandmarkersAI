## Vertex AI ML Workflow

The `ml-workflow` folder contains the Vertex AI Pipeline used for LandmarkersAI.

The directory is hyphenated, so workflow files are executed by path. The
importable model and data code remains in the repository's `modeling/` and
`data/` projects.

The combined pipeline has three stages:

1. Run approved LandmarkersAI data preparation.
2. Create temporal splits, validate the manifest, and publish the training dataset.
3. Submit the packaged trainer, which trains locally in its Vertex worker and
   uploads the model bundle, evaluation outputs, and run metadata.

### Automated retraining and gate

`.github/workflows/ml-automation.yaml` checks on the first day of each month
and by manual dispatch from `main`. It downloads the current NYC LPC permits,
applies the same labeling and eligibility rules as dataset preparation, and
counts eligible training permits received since the last promoted model's
training cutoff. At least 500 new permits, including 10 Commission cases, are
required. A missing or legacy marker uses the current model's 2024-01-01
training cutoff, so the first run can train on eligible later records. An
insufficient batch skips App CI, Model CI, and Vertex. A missing or invalid
source response fails before training. The marker advances only after model
promotion and dispatch of the app deployment workflow, allowing failed
training or promotion to be retried. Each training run uses a unique
`github-<run number>-<attempt>` ID for the trainer archive,
dataset, model bundle, and pipeline evidence. Its pipeline job record links the
source commit, dataset manifest, and model output. The run's metrics and gate
result are retained as a GitHub Actions artifact under
`docs/evidence/milestone5/ml-runs/<run ID>/`.

The monthly pipeline trains on permits received before the two most recently
completed calendar quarters. It uses the earlier of those quarters for
validation and the later for development testing. A permit must have an
approved label and a decision before its split cutoff. For example, a run in
December 2026 trains on eligible permits received before April 2026,
validates on April–June, and evaluates on July–September. The checked-in
static split configuration remains available for reproducing the original
prototype; the automation writes its resolved rolling dates into each run's
dataset manifest.

Run `bash deployment/scripts/setup-github-oidc.sh` as a project administrator,
then set the printed repository variables `GCP_WORKLOAD_IDENTITY_PROVIDER` and
`GCP_ML_AUTOMATION_SERVICE_ACCOUNT`. The bootstrap extends the main-only OIDC
provider to this workflow and grants its separate identity Vertex, bucket,
registry, and training-worker impersonation permissions. The Vertex training
worker also needs its existing GCS and Secret Manager access. The workflow
uses GitHub OIDC; no key is stored in the repository. GitHub Actions must
allow the workflow's `contents: write` and `actions: write` permissions so it
can publish the verified pin and dispatch the existing app release workflow.
If `main` rejects GitHub Actions pushes, the pin push fails and traffic
returns to the prior model. An authorized GitHub App token or an explicit
branch rule for this workflow is needed for fully automatic pin publication.

`scripts/check_ml_promotion.py` requires validation PR-AUC >= 0.30,
development-test PR-AUC >= 0.30, and development-test commission recall >=
0.55. The checked-in prototype measured 0.367, 0.359, and 0.620. The 2025
sample is a development test, not an untouched holdout. Missing, nonfinite,
or lower metrics fail the job. The gate also checks the run ID, trainer
version, dataset manifest hash and commit, and model output URI. A passing
gate starts a second job. It stages the candidate on the existing Vertex
endpoint with zero traffic, switches to it, checks `/predict` against that
run's artifact and image, and restores the prior traffic if verification
fails. On success, it commits the updated release lock and checksum to `main`
and dispatches the existing **Deploy app** workflow, which runs App and Model
CI before the GKE rollout. If the pin cannot be pushed, the workflow restores
the prior traffic. If the app release fails after the pin is pushed, the live
model and pin still match; inspect and rerun **Deploy app** from that commit.
The new model deployment does not need an API restart because the app calls a
stable Vertex endpoint. See `model-deploy/README.md` for the manual recovery
commands and evidence files.

Preparation, processing, and job submission run in the orchestration image.
The model-training worker runs from the published `trainer.tar.gz` archive and
does not require this repository checkout. The orchestration image is stored in
Google Artifact Registry, while Vertex AI executes the pipeline and stores its
artifacts in Google Cloud Storage.

### Prerequisites

Run these commands from the repository root.

Authenticate with Google Cloud using the user's Application Default
Credentials. Do not add a service-account key to this repository:

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project apcomp-215-508000
```

The canonical configuration is:

```bash
export GCP_PROJECT="apcomp-215-508000"
export GCP_REGION="us-central1"
export GCS_DATA_BUCKET="gs://landmarkersai"
export GCS_PIPELINE_ROOT="gs://landmarkersai/pipeline-root/"
# run_pipeline.sh derives run-specific trainer, dataset, and model URIs.
```

The packaged trainer retrieves the W&B API key from Secret Manager. Create the
`wandb-api-key` secret from a local `.env` file, then grant
`roles/secretmanager.secretAccessor` on that secret to
`ml-workflow@apcomp-215-508000.iam.gserviceaccount.com`. The key is not passed
through the pipeline or stored in the trainer archive.

The following prepared files must already exist (change the bucket to the ones you are using):

```text
gs://landmarkersai/datasets/prepared/lpc_permits.csv
gs://landmarkersai/datasets/prepared/lpc_buildings.csv
```

### Enable Required Google Cloud APIs

```bash
gcloud services enable \
  aiplatform.googleapis.com \
  artifactregistry.googleapis.com \
  storage.googleapis.com \
  --project="$GCP_PROJECT"
```

### Create the Required Resources Once

Create the Artifact Registry repository:

```bash
gcloud artifacts repositories create landmarkersai \
  --repository-format=docker \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT"
```

Configure Docker authentication:

```bash
gcloud auth configure-docker \
  "${GCP_REGION}-docker.pkg.dev"
```

### Run the Pipeline

Set the pipeline artifact location:

```bash
export GCS_PIPELINE_ROOT="gs://landmarkersai/pipeline-root/"
```

Then run:

```bash
bash ml-workflow/run_pipeline.sh
```

The script automatically:

1. Runs the modeling tests.
2. Builds the Docker image.
3. Pushes the image to Artifact Registry.
4. Publishes the trainer archive to the configured trainer location.
5. Compiles the preparation, processing, training, and combined pipeline YAMLs.
6. Submits the combined pipeline to Vertex AI.
7. Waits for the pipeline to finish.

The resulting pipeline graph is:

```text
Data preparation → Data processing → Packaged Vertex training
```

The generated stage templates are `preparation.yaml`, `processing.yaml`, and
`training.yaml`. The combined template is `pipeline.yaml`.

Each stage can also be submitted independently. Compile the templates first,
then run the stage you want with `run-stage`:

```bash
# Preparation only
uv run --project modeling --locked python ml-workflow/pipeline.py run-stage \
  --stage preparation \
  --project "$GCP_PROJECT" \
  --region "$GCP_REGION" \
  --pipeline-root "$GCS_PIPELINE_ROOT" \
  --raw-output-uri "${GCS_DATA_BUCKET}/datasets/raw/" \
  --prepared-output-uri "${GCS_DATA_BUCKET}/datasets/prepared/"

# Processing only, after prepared files exist in GCS
uv run --project modeling --locked python ml-workflow/pipeline.py run-stage \
  --stage processing \
  --project "$GCP_PROJECT" \
  --region "$GCP_REGION" \
  --pipeline-root "$GCS_PIPELINE_ROOT" \
  --prepared-permits-uri "${GCS_DATA_BUCKET}/datasets/prepared/lpc_permits.csv" \
  --prepared-buildings-uri "${GCS_DATA_BUCKET}/datasets/prepared/lpc_buildings.csv" \
  --dataset-uri "${GCS_DATA_BUCKET}/datasets/model-training/"

# Training only, after the processed dataset exists
uv run --project modeling --locked python ml-workflow/pipeline.py run-stage \
  --stage training \
  --project "$GCP_PROJECT" \
  --region "$GCP_REGION" \
  --pipeline-root "$GCS_PIPELINE_ROOT" \
  --dataset-uri "${GCS_DATA_BUCKET}/datasets/model-training/" \
  --trainer-package-uri "${GCS_DATA_BUCKET}/models/trainer/trainer.tar.gz" \
  --trainer-version current \
  --model-output-uri "${GCS_DATA_BUCKET}/models/" \
  --staging-bucket "$GCS_DATA_BUCKET"
```

### Inspect Pipeline Artifacts

Pipeline artifacts can be inspected with:

```bash
gcloud storage ls --recursive \
  gs://landmarkersai/pipeline-root/
```

The model bundle, evaluation outputs, and `run_metadata.json` are stored under
the generated model output URI. Model deployment is separate from this
training pipeline. After training, `model-deploy/run_deploy.sh` can register
the GCS model bundle and deploy it to a Vertex AI endpoint when online serving
is needed.
