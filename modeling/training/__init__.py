"""Side-effect-free model-training services and contracts."""

from .service import TrainingOperations, TrainingResult, run_training

__all__ = ["TrainingOperations", "TrainingResult", "run_training"]
