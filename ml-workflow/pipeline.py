"""Vertex AI Pipeline definition for LandmarkersAI."""

import argparse
import os

from google.cloud import aiplatform
from kfp import compiler, dsl
from kfp.dsl import (
    Artifact,
    ContainerSpec,
    Dataset,
    Input,
    Model,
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
            "uv", "run", "--project", "modeling", "--locked", "python",
            "ml-workflow/component_runner.py", "prepare",
        ],
        args=[
            "--raw-output-uri", raw_output_uri,
            "--prepared-output-uri", prepared_output_uri,
            "--prepared-permits-output", prepared_permits_uri,
            "--prepared-buildings-output", prepared_buildings_uri,
        ],
    )


@dsl.container_component
def data_processing_component(
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
    dataset_uri: str,
    prepared_dataset: Output[Dataset],
    dataset_uri_output: OutputPath(str),
):
    """Build temporal splits, validate the manifest, and publish the dataset."""

    return ContainerSpec(
        image=PIPELINE_IMAGE_URI,
        command=[
            "uv", "run", "--project", "modeling", "--locked", "python",
            "ml-workflow/component_runner.py", "process",
        ],
        args=[
            "--prepared-permits-uri", prepared_permits_uri,
            "--prepared-buildings-uri", prepared_buildings_uri,
            "--dataset-uri", dataset_uri,
            "--output-dir", prepared_dataset.path,
            "--dataset-uri-output", dataset_uri_output,
        ],
    )


@dsl.container_component
def training_component(
    prepared_dataset: Input[Dataset],
    dataset_uri: str,
    model_output: Output[Model],
    evaluation_output: Output[Artifact],
):
    """Train and package the LandmarkersAI model."""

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
            "train",
        ],
        args=[
            "--dataset-dir",
            prepared_dataset.path,
            "--dataset-uri",
            dataset_uri,
            "--model-dir",
            model_output.path,
            "--evaluation-dir",
            evaluation_output.path,
        ],
    )


@dsl.container_component
def evaluation_component(
    model: Input[Model],
    evaluation: Input[Artifact],
    report: Output[Artifact],
):
    """Create the final evaluation report."""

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
            "evaluate",
        ],
        args=[
            "--model-dir",
            model.path,
            "--evaluation-dir",
            evaluation.path,
            "--output",
            report.path,
        ],
    )


@dsl.pipeline(name="landmarkers-ai-training-pipeline")
def landmarkers_pipeline(
    raw_output_uri: str,
    prepared_output_uri: str,
    dataset_uri: str,
):
    """Connect preparation, processing, training, and evaluation."""

    preparation_task = data_preparation_component(
        raw_output_uri=raw_output_uri,
        prepared_output_uri=prepared_output_uri,
    )

    processing_task = data_processing_component(
        prepared_permits_uri=preparation_task.outputs["prepared_permits_uri"],
        prepared_buildings_uri=preparation_task.outputs["prepared_buildings_uri"],
        dataset_uri=dataset_uri,
    )

    training_task = training_component(
        prepared_dataset=processing_task.outputs["prepared_dataset"],
        dataset_uri=processing_task.outputs["dataset_uri_output"],
    )

    evaluation_component(
        model=training_task.outputs["model_output"],
        evaluation=training_task.outputs[
            "evaluation_output"
        ],
    )


def compile_pipeline(output_path: str) -> None:
    """Compile the pipeline into a YAML template."""

    compiler.Compiler().compile(
        pipeline_func=landmarkers_pipeline,
        package_path=output_path,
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
        },
        enable_caching=False,
    )

    job.run(sync=True)


def main() -> None:
    """Compile or submit the pipeline."""

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=["compile", "run"],
    )
    parser.add_argument(
        "--output",
        default="ml-workflow/pipeline.yaml",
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

    args = parser.parse_args()

    if args.command == "compile":
        compile_pipeline(args.output)
        return

    required_values = {
        "project": args.project,
        "pipeline-root": args.pipeline_root,
        "raw-output-uri": args.raw_output_uri,
        "prepared-output-uri": args.prepared_output_uri,
        "dataset-uri": args.dataset_uri,
    }

    missing = [
        name
        for name, value in required_values.items()
        if not value
    ]

    if missing:
        parser.error(
            "Missing required run arguments: "
            + ", ".join(missing)
        )

    run_pipeline(
        template_path=args.output,
        project=args.project,
        region=args.region,
        pipeline_root=args.pipeline_root,
        raw_output_uri=args.raw_output_uri,
        prepared_output_uri=args.prepared_output_uri,
        dataset_uri=args.dataset_uri,
    )


if __name__ == "__main__":
    main()
