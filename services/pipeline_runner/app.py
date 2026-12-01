from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .orchestrator import (
    OrchestrationError,
    run_landmarkers_ai_workflow,
)

app = FastAPI(title="LandmarkersAI Orchestrator")


class AnalysisRequest(BaseModel):
    address: str
    proposed_work: str
    operating_mode: str = "BALANCED"


@app.post("/analyze")
def analyze(request: AnalysisRequest):
    try:
        return run_landmarkers_ai_workflow(
            request.address,
            request.proposed_work,
            request.operating_mode,
        )
    except OrchestrationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
