"""Upload the trained bundle to Vertex AI and deploy it to an endpoint.

This is intentionally separate from pipeline.py and the existing orchestrator.
Run it only after the Vertex training pipeline has uploaded a model bundle to
Cloud Storage and a serving image has been pushed to Artifact Registry.
"""

from __future__ import annotations

import argparse

from google.cloud import aiplatform


def main() -> None:
    """Register the GCS model bundle, create an endpoint, and deploy it."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--region", default="us-central1")
    parser.add_argument(
        "--model-artifact-uri",
        required=True,
        help="GCS prefix containing model.cbm and the other bundle files.",
    )
    parser.add_argument(
        "--serving-image-uri",
        required=True,
        help="Artifact Registry URI for Dockerfile.",
    )
    parser.add_argument(
        "--endpoint-display-name",
        default="landmarkers-ai-pathway-endpoint",
    )
    parser.add_argument("--model-display-name", default="landmarkers-ai-pathway")
    parser.add_argument("--machine-type", default="n1-standard-2")
    parser.add_argument(
        "--service-account",
        help="Optional Vertex prediction service account email.",
    )
    args = parser.parse_args()

    # Select the same project and region used by the training pipeline.
    aiplatform.init(project=args.project, location=args.region)

    # Register the existing model bundle with a custom prediction container.
    model = aiplatform.Model.upload(
        display_name=args.model_display_name,
        artifact_uri=args.model_artifact_uri,
        serving_container_image_uri=args.serving_image_uri,
        serving_container_ports=[8080],
        serving_container_health_route="/health",
        serving_container_predict_route="/predict",
    )
    model.wait()
    print(f"Registered model: {model.resource_name}")

    # Create a reusable online prediction endpoint.
    endpoint = aiplatform.Endpoint.create(
        display_name=args.endpoint_display_name,
    )
    endpoint.wait()

    # Deploy the registered model to one CPU replica.
    deploy_kwargs = {
        "endpoint": endpoint,
        "deployed_model_display_name": args.model_display_name,
        "machine_type": args.machine_type,
        "min_replica_count": 1,
        "max_replica_count": 1,
        "traffic_percentage": 100,
        "deploy_request_timeout": 1800,
    }
    if args.service_account:
        deploy_kwargs["service_account"] = args.service_account

    model.deploy(**deploy_kwargs)

    print(f"Endpoint: {endpoint.resource_name}")
    print(f"Endpoint ID: {endpoint.name.rsplit('/', 1)[-1]}")
    print("The endpoint is ready for JSON requests at /predict.")


if __name__ == "__main__":
    main()
