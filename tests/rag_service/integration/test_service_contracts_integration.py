"""Collect the service's existing, offline HTTP and snapshot integration cases in CI."""

from services.rag_service.tests.test_chroma_http_serving import HttpManifestTests, RetrievalOnlyTests
from services.rag_service.tests.test_prediction_unavailable import PredictionUnavailableTests
from services.rag_service.tests.test_rag_cloud import CloudWorkflowTests
from services.rag_service.tests.test_rag_restore_increment import RestoreSnapshotTests
from services.rag_service.tests.test_rag_serving_increment import HttpServingTests

__all__ = [
    "CloudWorkflowTests",
    "HttpManifestTests",
    "HttpServingTests",
    "PredictionUnavailableTests",
    "RestoreSnapshotTests",
    "RetrievalOnlyTests",
]
