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
export TRAINER_PACKAGE_URI="gs://landmarkersai/models/trainer/trainer.tar.gz"
export DATASET_URI="gs://landmarkersai/datasets/model-training/"
export MODEL_OUTPUT_URI="gs://landmarkersai/models/"

# Dataset versioning is provided by the committed DVC pointers and the
# manifest hashes, not by adding a timestamp to the GCS path.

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
