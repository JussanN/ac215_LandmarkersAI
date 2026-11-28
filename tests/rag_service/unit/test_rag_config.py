"""Unit tests for RAG service configuration module."""

from src import config


class TestRagConfig:
    """Validate default configuration values, prompts, and constants."""

    def test_collection_name(self):
        assert config.COLLECTION_NAME == "nyc_landmarks"

