"""Local same-origin browser companion for Liam's existing M4 orchestrator."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import council, precedents
from .context import ResultStore, make_snapshot
from .grounded_fallback import apply_fallback

HERE = Path(__file__).resolve().parent
SAMPLE = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
MODE = os.environ.get("DESK_MODE", "demo").lower()
if MODE not in {"demo", "live"}:
    raise ValueError("DESK_MODE must be demo or live")
ANALYZE_URL = os.environ.get("DESK_ANALYZE_URL", "http://127.0.0.1:18080/analyze")
COOKIE = "landmarkers_desk_session"
SESSION_SECRET = secrets.token_bytes(32)
store = ResultStore()
app = FastAPI(title="LandmarkersAI Research Desk")
app.mount("/assets", StaticFiles(directory=HERE / "ui"), name="assets")


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Proposal(StrictInput):
    address: str = Field(min_length=1, max_length=320)
    proposed_work: str = Field(min_length=1, max_length=4000)


class Question(StrictInput):
    analysis_id: str = Field(min_length=1, max_length=120)
    question: str = Field(min_length=1, max_length=1500)
    mode: Literal["quick", "council"] = "quick"
    previous_turn_id: str | None = Field(default=None, min_length=1, max_length=120)


def signed_session(nonce):
    signature = hmac.new(SESSION_SECRET, nonce.encode("ascii"), hashlib.sha256).hexdigest()
    return nonce + "." + signature


@app.middleware("http")
async def session_cookie(request: Request, call_next):
    token = request.cookies.get(COOKIE, "")
    nonce = token.split(".", 1)[0]
    valid = (len(nonce) == 32 and token.isascii()
             and secrets.compare_digest(token, signed_session(nonce)))
    if not valid:
        nonce = secrets.token_hex(16)
    request.state.owner = nonce
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    if not valid:
        response.set_cookie(COOKIE, signed_session(nonce), httponly=True, samesite="strict",
                            secure=request.url.scheme == "https", path="/")
    return response


@app.get("/", include_in_schema=False)
async def main_window():
    return FileResponse(HERE / "ui" / "index.html")


@app.get("/chat-window", include_in_schema=False)
async def chat_window():
    return FileResponse(HERE / "ui" / "chat.html")


@app.get("/precedent-example", include_in_schema=False)
async def precedent_example():
    return FileResponse(HERE / "ui" / "precedent-example.html")


@app.get("/api/examples/walton")
async def historical_comparison():
    return precedents.historical_example()


@app.get("/api/config")
async def config():
    return {"mode": MODE, "council_available": MODE == "demo" or council.council_configured(),
            "default_address": SAMPLE["request"]["address"],
            "default_work": SAMPLE["request"]["proposed_work"]}


async def fetch_analysis(proposal):
    try:
        host = httpx.URL(ANALYZE_URL).host
        use_env = host not in {"127.0.0.1", "::1", "localhost"}
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=5), trust_env=use_env) as client:
            reply = await client.post(ANALYZE_URL, json=proposal.model_dump())
            reply.raise_for_status()
            body = reply.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "Analysis timed out. Check the orchestrator and retry.") from None
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Analysis service failed. Check the existing orchestrator and its logs.") from None
    if not isinstance(body, dict) or not isinstance(body.get("prediction"), dict):
        raise HTTPException(502, "Analysis service returned an unrecognized response.")
    return body


@app.post("/api/analyze")
async def analyze(proposal: Proposal, request: Request):
    if MODE == "demo":
        if any(getattr(proposal, field) != SAMPLE["request"][field] for field in ("address", "proposed_work")):
            raise HTTPException(422, "Saved demo covers the displayed 17 King Street proposal. Restore its inputs or start live mode.")
        body = SAMPLE["response"]
    else:
        body = await fetch_analysis(proposal)
    snapshot = make_snapshot(proposal.address, proposal.proposed_work, body)
    snapshot["comparison"] = precedents.build_comparison(snapshot)
    return store.save(request.state.owner, snapshot)


def own_result(request, analysis_id):
    snapshot = store.load(request.state.owner, analysis_id)
    if snapshot is None:
        raise HTTPException(404, "Result is unavailable in this session or expired. Run the analysis again.")
    return snapshot


@app.get("/api/results/{analysis_id}")
async def result(analysis_id: str, request: Request):
    return own_result(request, analysis_id)


@app.post("/api/chat")
async def chat(question: Question, request: Request):
    owner = request.state.owner
    snapshot = own_result(request, question.analysis_id)
    history = ()
    if question.previous_turn_id is not None:
        history = store.turn_history(owner, question.analysis_id, question.previous_turn_id)
        if history is None:
            raise HTTPException(404, "Previous reply is unavailable for this analysis. Start a new question.")
    # Previous replies clarify references in follow-ups. The saved evidence remains the authority.
    context = {**snapshot, "history": [{"question": q, "answer": a} for q, a in history]}
    reply = precedents.comparison_reply(snapshot, question.question)
    if reply is None:
        try:
            reply = await council.answer_question(context, question.question, question.mode, MODE == "demo")
        except Exception:
            raise HTTPException(503, "The research assistant is unavailable. Your saved analysis is still available.") from None
        if MODE == "live":
            reply = apply_fallback(context, question.question, reply)
    turn_id = None
    can_continue = reply.get("status") in ("answered", "insufficient_context") or (
        reply.get("answer_origin") in ("saved_analysis", "partial_review") and bool(reply.get("citations"))
    )
    if can_continue and isinstance(reply.get("answer"), str):
        turn_id = store.record_turn(owner, question.analysis_id, history, question.question, reply["answer"])
        if turn_id is None:
            raise HTTPException(404, "Result expired during review. Run the analysis again.")
    return {**reply, "analysis_id": question.analysis_id, "turn_id": turn_id}
