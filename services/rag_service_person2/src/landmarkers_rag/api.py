"""Service factory: importing this module opens no DB and performs no API call."""
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from . import __version__
from .config import Settings
from .schemas import QueryRequest
from .service import RAGService, RequestFailed


def create_app(settings: Settings | None = None, service=None):
    settings = settings or Settings.from_env()
    service = service or RAGService(settings)

    @asynccontextmanager
    async def lifespan(app):
        yield
        service.close()

    app = FastAPI(title="Landmarkers Person 2 RAG", version=__version__, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                       allow_credentials=False)

    @app.get("/health")
    def health():
        return {"status": "alive", "service": "person2-rag", "version": __version__}

    @app.get("/ready")
    def ready():
        try:
            return {"status": "ready", "index": service.retriever.manifest,
                    "provider_connectivity": "not_checked"}
        except Exception:
            raise HTTPException(503, detail="Index unavailable or configuration mismatch; prepare/index then restart") from None

    def run(request, retrieve_only=False):
        try:
            return service.run(request, retrieve_only=retrieve_only)
        except RequestFailed as exc:
            raise HTTPException(502 if exc.code == "grounding_validation_failed" else 503,
                                detail={"code": exc.code, "trace_id": exc.trace_id}) from None
        except OSError:
            raise HTTPException(503, detail="Trace storage unavailable") from None

    @app.post("/retrieve")
    def retrieve(request: QueryRequest):
        return run(request, True)

    @app.post("/query")
    def query(request: QueryRequest):
        return run(request)

    return app
