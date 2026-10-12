"""Environment is read when an app/CLI is created, never during module import."""
from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("var")
    embedding_backend: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    synthesis_backend: str = "gemini"
    generative_model: str = "gemini-3.1-flash-lite"
    google_api_mode: str = "developer"
    gcp_project: str = ""
    gcp_location: str = "global"
    embedding_location: str = "us-central1"
    chroma_host: str = ""
    chroma_port: int = 8000
    chroma_ssl: bool = False
    trace_mode: str = "full"
    allow_fixture: bool = False
    cors_origins: tuple[str, ...] = ("http://localhost:8080", "http://127.0.0.1:8080")
    timeout_ms: int = 60000

    def __post_init__(self):
        if self.embedding_backend not in {"gemini", "hash"}:
            raise ValueError("EMBEDDING_BACKEND must be gemini or hash")
        if self.synthesis_backend not in {"gemini", "extractive"}:
            raise ValueError("SYNTHESIS_BACKEND must be gemini or extractive")
        if self.google_api_mode not in {"developer", "vertex"}:
            raise ValueError("GOOGLE_API_MODE must be developer or vertex")
        if self.trace_mode not in {"full", "metadata"}:
            raise ValueError("TRACE_MODE must be full or metadata")
        if not 128 <= self.embedding_dimensions <= 3072:
            raise ValueError("EMBEDDING_DIMENSIONS must be 128..3072")
        if not 1 <= self.chroma_port <= 65535 or self.timeout_ms < 1000:
            raise ValueError("Invalid Chroma port or timeout")
        if "*" in self.cors_origins:
            raise ValueError("Set explicit CORS origins")

    @classmethod
    def from_env(cls):
        return cls(
            data_dir=Path(os.getenv("RAG_DATA_DIR", "var")),
            embedding_backend=os.getenv("EMBEDDING_BACKEND", "gemini"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
            embedding_dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "768")),
            synthesis_backend=os.getenv("SYNTHESIS_BACKEND", "gemini"),
            generative_model=os.getenv("GENERATIVE_MODEL", "gemini-3.1-flash-lite"),
            google_api_mode=os.getenv("GOOGLE_API_MODE", "developer"),
            gcp_project=os.getenv("GCP_PROJECT", os.getenv("GOOGLE_CLOUD_PROJECT", "")),
            gcp_location=os.getenv("GCP_LOCATION", "global"),
            embedding_location=os.getenv("EMBEDDING_LOCATION", "us-central1"),
            chroma_host=os.getenv("CHROMA_SERVER_HOST", ""),
            chroma_port=int(os.getenv("CHROMA_SERVER_PORT", "8000")),
            chroma_ssl=os.getenv("CHROMA_SSL", "false").lower() == "true",
            trace_mode=os.getenv("TRACE_MODE", "full"),
            allow_fixture=os.getenv("ALLOW_FIXTURE", "false").lower() == "true",
            cors_origins=tuple(x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080").split(",") if x.strip()),
            timeout_ms=int(os.getenv("GOOGLE_TIMEOUT_MS", "60000")),
        )
