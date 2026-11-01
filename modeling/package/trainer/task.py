"""Execute the existing LandmarkersAI model trainer as a package task."""

from __future__ import annotations

import argparse
from pathlib import Path


def arguments() -> argparse.Namespace:
    """Read the explicit inputs used by one packaged training task."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-manifest", required=True, type=Path)
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--config", type=Path)
    return parser.parse_args()


def run_existing_training(
    dataset_manifest: Path, model_directory: Path, config_path: Path | None,
) -> Path:
    """Delegate to the current trainer instead of reimplementing model behavior."""
    from modeling.train_pathway_model import DEFAULT_CONFIG, run_all

    model_directory = Path(model_directory)
    return run_all(
        config_path or DEFAULT_CONFIG,
        dataset_manifest,
        model_directory=model_directory,
        evaluation_directory=model_directory.parent / "evaluation",
    )


def main() -> None:
    """Run the packaged task with the same manifest-aware training implementation."""
    args = arguments()
    bundle = run_existing_training(args.dataset_manifest, args.model_dir, args.config)
    print(f"Packaged model: {bundle}")


if __name__ == "__main__":
    main()
