## Vertex AI ML Workflow

The `ml_workflow` folder contains the Vertex AI Pipeline used for Milestone 3.

The pipeline has three steps:

1. Download prepared permit and building datasets from GCS and create the dataset splits.
2. Train and package the existing LandmarkersAI model.
3. Create an evaluation report.

Each step runs inside the same Docker image. The image is stored in Google Artifact Registry, while Vertex AI executes the pipeline and stores its artifacts in Google Cloud Storage.

### Prerequisites

Run these commands from the repository root.

Authenticate with Google Cloud:

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project your_project
```

Set the project and region:

```bash
export GCP_PROJECT="your_project"
export GCP_REGION="us-central1"
```

The following prepared files must already exist (change the bucket to the ones you are using):

```text
gs://ac215-landmarkersai-data-test/datasets/prepared/lpc_permits.csv
gs://ac215-landmarkersai-data-test/datasets/prepared/lpc_buildings.csv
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

Create a GCS bucket for Vertex pipeline artifacts:

```bash
gcloud storage buckets create \
  gs://ac215-2542-jussa-m3-pipeline \
  --project="$GCP_PROJECT" \
  --location="$GCP_REGION"
```

Configure Docker authentication:

```bash
gcloud auth configure-docker \
  "${GCP_REGION}-docker.pkg.dev"
```

### Configure IAM Permissions

The Vertex runtime service account is usually the default Compute Engine service account:

```bash
PROJECT_NUMBER="$(gcloud projects describe "$GCP_PROJECT" \
  --format="value(projectNumber)")"

export VERTEX_RUNTIME_SA=\
"${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
```

Allow Vertex to read the prepared input files:

```bash
gcloud storage buckets add-iam-policy-binding \
  gs://ac215-landmarkersai-data-test \
  --member="serviceAccount:${VERTEX_RUNTIME_SA}" \
  --role="roles/storage.objectViewer"
```

Allow Vertex to read and write pipeline artifacts:

```bash
gcloud storage buckets add-iam-policy-binding \
  gs://ac215-2542-jussa-m3-pipeline \
  --member="serviceAccount:${VERTEX_RUNTIME_SA}" \
  --role="roles/storage.objectAdmin"
```

Allow Vertex to pull the Docker image:

```bash
gcloud artifacts repositories add-iam-policy-binding \
  landmarkersai \
  --location="$GCP_REGION" \
  --project="$GCP_PROJECT" \
  --member="serviceAccount:${VERTEX_RUNTIME_SA}" \
  --role="roles/artifactregistry.reader"
```

### Run the Pipeline

Set the pipeline artifact location:

```bash
export PIPELINE_ROOT=\
"gs://ac215-2542-jussa-m3-pipeline/pipeline-root"
```

Then run:

```bash
bash ml_workflow/run_pipeline.sh
```

The script automatically:

1. Runs the modeling tests.
2. Builds the Docker image.
3. Pushes the image to Artifact Registry.
4. Compiles `ml_workflow/pipeline.py` into `ml_workflow/pipeline.yaml`.
5. Submits the pipeline to Vertex AI.
6. Waits for the pipeline to finish.

The resulting pipeline graph is:

```text
Preprocessing → Training → Evaluation
```

### Inspect Pipeline Artifacts

Pipeline artifacts can be inspected with:

```bash
gcloud storage ls --recursive \
  gs://ac215-2542-jussa-m3-pipeline/pipeline-root/
```

The training output is stored as a Vertex Pipeline artifact. It is not automatically deployed as a prediction endpoint.
