"""Vertex AI Pipeline definition for LandmarkersAI."""

import argparse
import json
import os
from pathlib import Path

from google.cloud import aiplatform
from kfp import compiler, dsl
from kfp.dsl import (
    ContainerSpec,
    Dataset,
    Output,
    OutputPath,
)


# The image must already exist in Artifact Registry.
PIPELINE_IMAGE_URI = os.environ["PIPELINE_IMAGE_URI"]


@dsl.container_component
def data_preparation_component(
    raw_output_uri: str,
    prepared_output_uri: str,
    prepared_permits_uri: OutputPath(str),
    prepared_buildings_uri: OutputPath(str),
):
    """Run approved LandmarkersAI preparation and publish prepared inputs."""

    return ContainerSpec(
        image=PIPELINE_IMAGE_URI,
        command=[
            "uv",
            "run",
            "--project",
            "modeling",
            "--locked",
            "python",
            "ml-workflow/component_runner.py",
            "prepare",
        ],
        args=[
            "--raw-output-uri",
            raw_output_uri,
            "--prepared-output-uri",
            prepared_output_uri,
            "--prepared-permits-output",
            prepared_permits_uri,
            "--prepared-buildings-output",
            prepared_buildings_uri,
        ],
    )


@dsl.container_component
def data_processing_component(
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
    dataset_uri: str,
    prepared_dataset: Output[Dataset],
    dataset_uri_output: OutputPath(str),
    as_of_date: str = "",
):
    """Build temporal splits, validate the manifest, and publish the dataset."""

    return ContainerSpec(
        image=PIPELINE_IMAGE_URI,
        command=[
            "uv",
            "run",
            "--project",
            "modeling",
            "--locked",
            "python",
            "ml-workflow/component_runner.py",
            "process",
        ],
        args=[
            "--prepared-permits-uri",
            prepared_permits_uri,
            "--prepared-buildings-uri",
            prepared_buildings_uri,
            "--dataset-uri",
            dataset_uri,
            "--output-dir",
            prepared_dataset.path,
            "--dataset-uri-output",
            dataset_uri_output,
            "--as-of-date",
            as_of_date,
        ],
    )


@dsl.container_component
def training_component(
    dataset_uri: str,
    trainer_package_uri: str,
    trainer_version: str,
    model_output_uri: str,
    project: str,
    region: str,
    staging_bucket: str,
    run_id: str,
):
    """Submit the manifest-driven packaged trainer to Vertex AI."""

    return ContainerSpec(
        image=PIPELINE_IMAGE_URI,
        command=[
            "uv",
            "run",
            "--project",
            "modeling",
            "--locked",
            "python",
            "-m",
            "modeling.cli",
        ],
        args=[
            "--dataset-uri",
            dataset_uri,
            "--trainer-package-uri",
            trainer_package_uri,
            "--trainer-version",
            trainer_version,
            "--model-output-uri",
            model_output_uri,
            "--project",
            project,
            "--region",
            region,
            "--staging-bucket",
            staging_bucket,
            "--run-id",
            run_id,
        ],
    )


@dsl.pipeline(name="landmarkers-ai-preparation-pipeline")
def preparation_pipeline(raw_output_uri: str, prepared_output_uri: str):
    """Run only LandmarkersAI data preparation."""
    data_preparation_component(
        raw_output_uri=raw_output_uri,
        prepared_output_uri=prepared_output_uri,
    )


@dsl.pipeline(name="landmarkers-ai-processing-pipeline")
def processing_pipeline(
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
    dataset_uri: str,
    as_of_date: str = "",
):
    """Run only temporal dataset processing and publication."""
    data_processing_component(
        prepared_permits_uri=prepared_permits_uri,
        prepared_buildings_uri=prepared_buildings_uri,
        dataset_uri=dataset_uri,
        as_of_date=as_of_date,
    )


@dsl.pipeline(name="landmarkers-ai-training-pipeline")
def training_pipeline(
    dataset_uri: str,
    trainer_package_uri: str,
    trainer_version: str,
    model_output_uri: str,
    project: str,
    region: str,
    staging_bucket: str,
    run_id: str = "manual",
):
    """Submit only the packaged LandmarkersAI trainer."""
    training_component(
        dataset_uri=dataset_uri,
        trainer_package_uri=trainer_package_uri,
        trainer_version=trainer_version,
        model_output_uri=model_output_uri,
        project=project,
        region=region,
        staging_bucket=staging_bucket,
        run_id=run_id,
    )


@dsl.pipeline(name="landmarkers-ai-full-pipeline")
def landmarkers_pipeline(
    raw_output_uri: str,
    prepared_output_uri: str,
    dataset_uri: str,
    trainer_package_uri: str,
    trainer_version: str,
    model_output_uri: str,
    project: str,
    region: str,
    staging_bucket: str,
    run_id: str,
    as_of_date: str = "",
):
    """Connect preparation, processing, and packaged training."""

    preparation_task = data_preparation_component(
        raw_output_uri=raw_output_uri,
        prepared_output_uri=prepared_output_uri,
    )

    processing_task = data_processing_component(
        prepared_permits_uri=preparation_task.outputs["prepared_permits_uri"],
        prepared_buildings_uri=preparation_task.outputs["prepared_buildings_uri"],
        dataset_uri=dataset_uri,
        as_of_date=as_of_date,
    )
    processing_task.after(preparation_task)

    training_task = training_component(
        dataset_uri=processing_task.outputs["dataset_uri_output"],
        trainer_package_uri=trainer_package_uri,
        trainer_version=trainer_version,
        model_output_uri=model_output_uri,
        project=project,
        region=region,
        staging_bucket=staging_bucket,
        run_id=run_id,
    )
    training_task.after(processing_task)


def compile_pipeline(output_path: str, output_dir: str | None = None) -> None:
    """Compile the combined and individual stage pipeline templates."""

    compiler.Compiler().compile(
        pipeline_func=landmarkers_pipeline,
        package_path=output_path,
    )

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        stage_pipelines = {
            "preparation.yaml": preparation_pipeline,
            "processing.yaml": processing_pipeline,
            "training.yaml": training_pipeline,
        }
        for filename, pipeline_func in stage_pipelines.items():
            compiler.Compiler().compile(
                pipeline_func=pipeline_func,
                package_path=os.path.join(output_dir, filename),
            )

    print(f"Pipeline compiled to {output_path}")


def run_pipeline(
    template_path: str,
    project: str,
    region: str,
    pipeline_root: str,
    raw_output_uri: str,
    prepared_output_uri: str,
    dataset_uri: str,
    trainer_package_uri: str,
    trainer_version: str,
    model_output_uri: str,
    staging_bucket: str,
    run_id: str,
    run_record: str | None = None,
    as_of_date: str = "",
) -> None:
    """Submit the pipeline to the selected Vertex project and region."""

    aiplatform.init(
        project=project,
        location=region,
    )

    job = aiplatform.PipelineJob(
        display_name="landmarkers-ai-training-pipeline",
        template_path=template_path,
        project=project,
        location=region,
        pipeline_root=pipeline_root,
        parameter_values={
            "raw_output_uri": raw_output_uri,
            "prepared_output_uri": prepared_output_uri,
            "dataset_uri": dataset_uri,
            "trainer_package_uri": trainer_package_uri,
            "trainer_version": trainer_version,
            "model_output_uri": model_output_uri,
            "project": project,
            "region": region,
            "staging_bucket": staging_bucket,
            "run_id": run_id,
            "as_of_date": as_of_date,
        },
        enable_caching=False,
    )

    job.run(
        sync=True,
        service_account="ml-workflow@apcomp-215-508000.iam.gserviceaccount.com",
    )
    print(f"Vertex pipeline run: {job.resource_name}")
    if run_record:
        destination = Path(run_record)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "pipeline_job": job.resource_name,
                    "project": project,
                    "region": region,
                    "dataset_uri": dataset_uri,
                    "model_output_uri": model_output_uri,
                    "trainer_package_uri": trainer_package_uri,
                    "trainer_version": trainer_version,
                },
                indent=2,
            )
            + "\n"
        )


def run_stage(
    stage: str,
    template_path: str,
    project: str,
    region: str,
    pipeline_root: str,
    parameter_values: dict[str, str],
) -> None:
    """Submit one independently runnable pipeline stage."""
    aiplatform.init(project=project, location=region)
    job = aiplatform.PipelineJob(
        display_name=f"landmarkers-ai-{stage}-pipeline",
        template_path=template_path,
        project=project,
        location=region,
        pipeline_root=pipeline_root,
        parameter_values=parameter_values,
        enable_caching=False,
    )
    job.run(
        sync=True,
        service_account="ml-workflow@apcomp-215-508000.iam.gserviceaccount.com",
    )


def main() -> None:
    """Compile or submit the pipeline."""

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=["compile", "run", "run-stage"],
    )
    parser.add_argument(
        "--output",
        default="ml-workflow/pipeline.yaml",
    )
    parser.add_argument(
        "--output-dir",
        default="ml-workflow",
    )
    parser.add_argument(
        "--project",
    )
    parser.add_argument(
        "--region",
        default="us-central1",
    )
    parser.add_argument(
        "--pipeline-root",
    )
    parser.add_argument(
        "--raw-output-uri",
    )
    parser.add_argument(
        "--prepared-output-uri",
    )
    parser.add_argument(
        "--dataset-uri",
    )
    parser.add_argument("--trainer-package-uri")
    parser.add_argument("--trainer-version")
    parser.add_argument("--run-id")
    parser.add_argument("--as-of-date", default="")
    parser.add_argument("--run-record")
    parser.add_argument("--model-output-uri")
    parser.add_argument("--staging-bucket")
    parser.add_argument(
        "--stage",
        choices=["preparation", "processing", "training"],
    )
    parser.add_argument("--prepared-permits-uri")
    parser.add_argument("--prepared-buildings-uri")

    args = parser.parse_args()

    if args.command == "compile":
        compile_pipeline(args.output, args.output_dir)
        return

    if args.command == "run-stage":
        required_stage_values = {
            "project": args.project,
            "region": args.region,
            "pipeline-root": args.pipeline_root,
            "stage": args.stage,
        }
        if args.stage == "preparation":
            required_stage_values.update(
                {
                    "raw-output-uri": args.raw_output_uri,
                    "prepared-output-uri": args.prepared_output_uri,
                }
            )
        elif args.stage == "processing":
            required_stage_values.update(
                {
                    "prepared-permits-uri": args.prepared_permits_uri,
                    "prepared-buildings-uri": args.prepared_buildings_uri,
                    "dataset-uri": args.dataset_uri,
                }
            )
        elif args.stage == "training":
            required_stage_values.update(
                {
                    "dataset-uri": args.dataset_uri,
                    "trainer-package-uri": args.trainer_package_uri,
                    "trainer-version": args.trainer_version,
                    "model-output-uri": args.model_output_uri,
                    "staging-bucket": args.staging_bucket,
                }
            )
        missing = [name for name, value in required_stage_values.items() if not value]
        if missing:
            parser.error("Missing required stage arguments: " + ", ".join(missing))

        stage_parameters = {
            "preparation": {
                "raw_output_uri": args.raw_output_uri,
                "prepared_output_uri": args.prepared_output_uri,
            },
            "processing": {
                "prepared_permits_uri": args.prepared_permits_uri,
                "prepared_buildings_uri": args.prepared_buildings_uri,
                "dataset_uri": args.dataset_uri,
                "as_of_date": args.as_of_date,
            },
            "training": {
                "dataset_uri": args.dataset_uri,
                "trainer_package_uri": args.trainer_package_uri,
                "trainer_version": args.trainer_version,
                "model_output_uri": args.model_output_uri,
                "project": args.project,
                "region": args.region,
                "staging_bucket": args.staging_bucket,
                "run_id": args.run_id or "manual",
            },
        }[args.stage]
        run_stage(
            stage=args.stage,
            template_path=f"ml-workflow/{args.stage}.yaml",
            project=args.project,
            region=args.region,
            pipeline_root=args.pipeline_root,
            parameter_values=stage_parameters,
        )
        return

    required_values = {
        "project": args.project,
        "pipeline-root": args.pipeline_root,
        "raw-output-uri": args.raw_output_uri,
        "prepared-output-uri": args.prepared_output_uri,
        "dataset-uri": args.dataset_uri,
        "trainer-package-uri": args.trainer_package_uri,
        "trainer-version": args.trainer_version,
        "model-output-uri": args.model_output_uri,
        "staging-bucket": args.staging_bucket,
        "run-id": args.run_id,
    }

    missing = [name for name, value in required_values.items() if not value]

    if missing:
        parser.error("Missing required run arguments: " + ", ".join(missing))

    run_pipeline(
        template_path=args.output,
        project=args.project,
        region=args.region,
        pipeline_root=args.pipeline_root,
        raw_output_uri=args.raw_output_uri,
        prepared_output_uri=args.prepared_output_uri,
        dataset_uri=args.dataset_uri,
        trainer_package_uri=args.trainer_package_uri,
        trainer_version=args.trainer_version,
        model_output_uri=args.model_output_uri,
        staging_bucket=args.staging_bucket,
        run_id=args.run_id,
        run_record=args.run_record,
        as_of_date=args.as_of_date,
    )


if __name__ == "__main__":
    main()
