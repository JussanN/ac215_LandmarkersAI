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

The canonical Phase 1 configuration is:

```bash
export GCP_PROJECT="apcomp-215-508000"
export GCP_REGION="us-central1"
export GCS_DATA_BUCKET="gs://ac215-landmarkersai-data"
export GCS_PIPELINE_ROOT="gs://ac215-landmarkersai-data/pipeline-root/"
export TRAINER_PACKAGE_URI="gs://ac215-landmarkersai-data/models/trainer/trainer.tar.gz"
export DATASET_URI="gs://ac215-landmarkersai-data/datasets/model-training/"
export MODEL_OUTPUT_URI="gs://ac215-landmarkersai-data/models/lpc-pathway/"

# Dataset versioning is provided by the committed DVC pointers and the
# manifest hashes, not by adding a timestamp to the GCS path.
```

The following prepared files must already exist (change the bucket to the ones you are using):

```text
gs://ac215-landmarkersai-data/datasets/prepared/lpc_permits.csv
gs://ac215-landmarkersai-data/datasets/prepared/lpc_buildings.csv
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
export GCS_PIPELINE_ROOT="gs://ac215-landmarkersai-data/pipeline-root/"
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
```

### Inspect Pipeline Artifacts

Pipeline artifacts can be inspected with:

```bash
gcloud storage ls --recursive \
  gs://ac215-landmarkersai-data/pipeline-root/
```

The model bundle, evaluation outputs, and `run_metadata.json` are stored under
the generated model output URI. Deployment is intentionally deferred; add a
LandmarkersAI-specific serving component only after the training pipeline is
validated.
