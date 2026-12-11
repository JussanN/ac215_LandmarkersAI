"""Upload the trained bundle to Vertex AI and deploy it to an endpoint.

This is intentionally separate from pipeline.py and the existing orchestrator.
Run it only after the Vertex training pipeline has uploaded a model bundle to
Cloud Storage and a serving image has been pushed to Artifact Registry.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from google.cloud import aiplatform


def main() -> None:
    """Register a bundle and deploy it to a new or reviewed existing endpoint."""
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
    parser.add_argument("--existing-endpoint", help="Full resource name of an existing Vertex endpoint")
    parser.add_argument("--gate-result", type=Path, help="Passing gate_result.json for this model run")
    parser.add_argument("--candidate-schema", type=Path, help="Downloaded feature_schema.json for this model run")
    parser.add_argument("--production-schema", type=Path, help="Reviewed classifier-schema.json")
    parser.add_argument("--validate-only", action="store_true", help="Check promotion evidence without cloud calls")
    parser.add_argument("--traffic-percentage", type=int, default=100)
    parser.add_argument("--deployment-record", type=Path, help="Write the new deployed model ID as JSON")
    parser.add_argument(
        "--service-account",
        help="Optional Vertex prediction service account email.",
    )
    args = parser.parse_args()
    if not 0 <= args.traffic_percentage <= 100:
        parser.error("Traffic percentage must be between 0 and 100")
    if args.deployment_record and not args.existing_endpoint:
        parser.error("A deployment record requires --existing-endpoint")

    if args.existing_endpoint:
        expected_endpoint = rf"projects/{re.escape(args.project)}/locations/{re.escape(args.region)}/endpoints/[0-9]+"
        if not re.fullmatch(expected_endpoint, args.existing_endpoint):
            parser.error("Existing endpoint must belong to the selected project and region")
        if not all((args.gate_result, args.candidate_schema, args.production_schema)):
            parser.error("Existing-endpoint promotion requires gate result and both classifier schemas")
        try:
            gate = json.loads(args.gate_result.read_text(encoding="utf-8"))
            candidate_schema = json.loads(args.candidate_schema.read_text(encoding="utf-8"))
            production_schema = json.loads(args.production_schema.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"Cannot validate promotion evidence: {exc}")
        if not isinstance(gate, dict) or gate.get("status") != "passed":
            parser.error("This model run did not pass the performance gate")
        expected_artifact_uri = str(gate.get("model_output_uri", "")).rstrip("/") + "/model/"
        if args.model_artifact_uri.rstrip("/") + "/" != expected_artifact_uri:
            parser.error("Model artifact URI does not match the gated run")
        if candidate_schema != production_schema:
            parser.error("Candidate classifier schema differs from the reviewed production schema")
    elif any((args.gate_result, args.candidate_schema, args.production_schema)):
        parser.error("Promotion evidence requires --existing-endpoint")
    if args.validate_only:
        if not args.existing_endpoint:
            parser.error("--validate-only requires --existing-endpoint")
        print("Promotion evidence and classifier schema passed preflight.")
        return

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

    if args.existing_endpoint:
        endpoint = aiplatform.Endpoint(args.existing_endpoint)
        old_model_ids = {item.id for item in endpoint.list_models()} if args.deployment_record else set()
    else:
        # Preserve the legacy manual path for creating a separate endpoint.
        endpoint = aiplatform.Endpoint.create(display_name=args.endpoint_display_name)
        endpoint.wait()

    # Deploy the registered model to one CPU replica.
    deploy_kwargs = {
        "endpoint": endpoint,
        "deployed_model_display_name": args.model_display_name,
        "machine_type": args.machine_type,
        "min_replica_count": 1,
        "max_replica_count": 1,
        "traffic_percentage": args.traffic_percentage,
        "deploy_request_timeout": 1800,
    }
    if args.service_account:
        deploy_kwargs["service_account"] = args.service_account

    model.deploy(**deploy_kwargs)
    if args.deployment_record:
        new_models = [item for item in endpoint.list_models() if item.id not in old_model_ids]
        if len(new_models) != 1:
            raise RuntimeError("Cannot identify exactly one new deployed model")
        args.deployment_record.parent.mkdir(parents=True, exist_ok=True)
        args.deployment_record.write_text(
            json.dumps(
                {
                    "endpoint": args.existing_endpoint,
                    "deployed_model_id": new_models[0].id,
                    "registered_model": model.resource_name,
                    "traffic_percentage": args.traffic_percentage,
                },
                indent=2,
            )
            + "\n"
        )

    print(f"Endpoint: {endpoint.resource_name}")
    print(f"Endpoint ID: {endpoint.name.rsplit('/', 1)[-1]}")
    print("The endpoint is ready for JSON requests at /predict.")


if __name__ == "__main__":
    main()
