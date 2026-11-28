"""System tests for LandmarkersAI RAG Service.

Scaffold for live container testing of RAG service over HTTP.

TODO: Start the RAG Docker container with a test-specific configuration.
TODO: Initialize a small test ChromaDB collection.
TODO: Validate retrieval results against known test documents.
TODO: Test Gemini response generation with mocked dependencies.
TODO: Enable the RAG system test in GitHub Actions once its container setup is ready.
"""

import os
import pytest
import requests

RAG_BASE_URL = os.environ.get("RAG_BASE_URL", "http://localhost:8001")


def is_rag_running() -> bool:
    """Check if the live RAG service is reachable."""
    try:
        response = requests.get(f"{RAG_BASE_URL}/health", timeout=2)
        return response.status_code == 200
    except Exception:
        return False

