"""NYC LPC RAG Service Package."""

# Import the settings instance from config.py to make it accessible at the package level
from src.config import BASE_DIR, GCP_PROJECT, GENERATIVE_MODEL

# Define explicit exports when using wildcard imports
__all__ = ["BASE_DIR", "GCP_PROJECT", "GENERATIVE_MODEL"]
