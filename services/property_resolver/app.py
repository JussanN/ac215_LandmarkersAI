"""Local Property Resolver HTTP API."""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from . import geosearch
from .schemas import PropertyResolution, ResolveAddressRequest

app = FastAPI(title="LandmarkersAI Property Resolver", version="0.1.0")


@app.get("/")
def root():
    return {"message": "Property Resolver API is running"}


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the Property Resolver HTTP service is running."""
    return {"status": "ok"}


@app.get("/livez")
def livez() -> dict[str, str]:
    return health()


@app.get("/readyz")
def readyz() -> dict[str, str]:
    return health()


@app.post(
    "/resolve",
    response_model=PropertyResolution,
    responses={code: {"model": PropertyResolution} for code in (400, 404, 500, 502, 504)},
)
def resolve(
    request: ResolveAddressRequest,
) -> PropertyResolution | JSONResponse:
    """Return a GeoSearch property match or a stable error response."""
    try:
        return geosearch.resolve_address(request.address)
    except geosearch.ResolverError as error:
        result = PropertyResolution(
            input_address=request.address,
            status=error.status,
            message=error.message,
        )
        return JSONResponse(status_code=error.status_code, content=result.model_dump())
    except Exception:
        result = PropertyResolution(
            input_address=request.address,
            status="error",
            message="An unexpected property resolver error occurred.",
        )
        return JSONResponse(status_code=500, content=result.model_dump())
