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
)


# The image must already exist in Artifact Registry.
PIPELINE_IMAGE_URI = os.environ["PIPELINE_IMAGE_URI"]


@dsl.container_component
def preprocessing_component(
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
    prepared_dataset: Output[Dataset],
):
    """Download data and create the modeling dataset."""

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
            "ml_workflow.component_runner",
            "preprocess",
        ],
        args=[
            "--prepared-permits-uri",
            prepared_permits_uri,
            "--prepared-buildings-uri",
            prepared_buildings_uri,
            "--output-dir",
            prepared_dataset.path,
        ],
    )


@dsl.container_component
def training_component(
    prepared_dataset: Input[Dataset],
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
            "-m",
            "ml_workflow.component_runner",
            "train",
        ],
        args=[
            "--dataset-dir",
            prepared_dataset.path,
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
            "-m",
            "ml_workflow.component_runner",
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
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
):
    """Connect preprocessing, training, and evaluation."""

    preprocessing_task = preprocessing_component(
        prepared_permits_uri=prepared_permits_uri,
        prepared_buildings_uri=prepared_buildings_uri,
    )

    training_task = training_component(
        prepared_dataset=preprocessing_task.outputs[
            "prepared_dataset"
        ],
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
    prepared_permits_uri: str,
    prepared_buildings_uri: str,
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
            "prepared_permits_uri": prepared_permits_uri,
            "prepared_buildings_uri": prepared_buildings_uri,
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
        default="ml_workflow/pipeline.yaml",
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
        "--prepared-permits-uri",
    )
    parser.add_argument(
        "--prepared-buildings-uri",
    )

    args = parser.parse_args()

    if args.command == "compile":
        compile_pipeline(args.output)
        return

    required_values = {
        "project": args.project,
        "pipeline-root": args.pipeline_root,
        "prepared-permits-uri": args.prepared_permits_uri,
        "prepared-buildings-uri": args.prepared_buildings_uri,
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
        prepared_permits_uri=args.prepared_permits_uri,
        prepared_buildings_uri=args.prepared_buildings_uri,
    )


if __name__ == "__main__":
    main()