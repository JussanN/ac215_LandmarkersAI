## Vertex AI ML Workflow

The `ml_workflow` folder contains the initial Vertex AI Pipeline structure for Milestone 3.

It reuses the existing modeling code to connect three steps: 

1. downloading the prepared permit data from GCS and creating the dataset splits, 
2. training the model, and 
3. collecting the evaluation results. 

The pipeline components run inside a shared Docker image published to Artifact Registry, while Vertex AI manages the execution order and stores the pipeline artifacts in GCS. The workflow is currently prepared for compilation and cloud execution once the required GCP permissions are available.