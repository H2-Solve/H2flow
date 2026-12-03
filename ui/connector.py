"""The backend of ui/H2Solve_v2_0.html: H2flow's answer, the raw model's answer and a status light.

Run from the repo root (it imports benchmarking/):

    python -m uvicorn ui.connector:app --port 5001

Endpoints:
    GET  /api/model  {"model": "gemma3:4b"} if Ollama answers and the model is pulled, else 503
    POST /api/base   {"question": "..."} -> {"answer", "latency_s", "truncated"}, raw model, no retrieval
    POST /api/rag    {"question": "...", "top_k": 3} -> H2flow's answer, SymPy label and the textbook sources it was given
"""

from __future__ import annotations

import os
from pathlib import Path
import sys

MODEL = "gemma3:4b"
REPO_ROOT = Path(__file__).resolve().parent.parent

# Make direct execution (`python ui/connector.py`) behave like the documented
# module invocation from the repository root.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import logging
import time

import httpx
import ollama
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from answer_check import boxed_answer
from benchmarking.ollama_client import OllamaClient, OllamaError, default_host
from RAG import main as rag
from search.index import get_client

# On Windows "localhost" tries IPv6 first and Ollama listens on IPv4 only,
# which adds ~2 s to every call, so default to 127.0.0.1.
OLLAMA_URL = default_host() if os.environ.get(
    "OLLAMA_HOST") else "http://127.0.0.1:11434"

# Same prompt and options as the benchmark's base arm, so the Default Result card
# shows what the baseline numbers measure.
BASE_PROMPT = (REPO_ROOT / "benchmarking" / "prompts" /
               "base_v1.txt").read_text(encoding="utf-8")
BASE_OPTIONS = {"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}

# How ChatOllama reports that Ollama is down, slow, or missing the model
MODEL_ERRORS = (ConnectionError, TimeoutError, httpx.HTTPError, ollama.ResponseError, ollama.RequestError)
SOURCES_TIMEOUT_S = 5
SOURCE_FIELDS = ("book_id", "module_id", "chapter", "title", "section", "excerpt")

logger = logging.getLogger(__name__)
app = FastAPI(title="H2Solve connector")

# The page is opened from disk (origin "null"), so allow any origin. Local use only.
app.add_middleware(CORSMiddleware, allow_origins=[
                   "*"], allow_methods=["*"], allow_headers=["*"])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    categories: list[str] = []  # sent by the page, not used yet
    top_k: int = Field(default=rag.PASSAGES, ge=1, le=5)  # how many textbook passages the model gets

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("the question is empty")
        return value.strip()


@app.get("/api/model")
def model_status() -> dict:
    try:
        OllamaClient(host=OLLAMA_URL, timeout_s=2).model_info(MODEL)
    except OllamaError as exc:
        raise HTTPException(
            status_code=503, detail=f"Ollama or {MODEL} unavailable: {exc}") from exc
    return {"model": MODEL}


@app.post("/api/base")
def base_answer(body: Question) -> dict:
    # .replace, not .format: the prompt contains \boxed{}
    prompt = BASE_PROMPT.replace("{problem}", body.question)
    try:
        res = OllamaClient(host=OLLAMA_URL).chat(
            MODEL, [{"role": "user", "content": prompt}], BASE_OPTIONS)
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "answer": res.content,
        "final_latex": boxed_answer(res.content),
        "latency_s": round(res.latency_s, 1),
        "truncated": res.truncated,
    }


def find_sources(question: str, top_k: int) -> list[dict]:
    """Textbook passages for a question. Fails fast, so a search outage doesn't delay the answer."""
    with get_client() as client:
        return rag.get_passages(question, top_k=top_k,
                                es=client.options(request_timeout=SOURCES_TIMEOUT_S, max_retries=0))


@app.post("/api/rag")
def rag_answer(body: Question) -> dict:
    """The model answers with the textbook passages found, then SymPy labels the answer."""
    start = time.perf_counter()
    try:
        documents, available = find_sources(body.question, body.top_k), True
    except Exception as exc:  # without search, the model answers alone
        logger.warning("Textbook sources are unavailable: %s", exc.__class__.__name__)
        documents, available = [], False
    try:
        result = rag.rag_with_verification(body.question, documents)
    except MODEL_ERRORS as exc:
        logger.warning("The model is unavailable: %r", exc)
        raise HTTPException(
            status_code=503, detail="The model is unavailable. Is Ollama running?") from exc
    if not result.verified:
        logger.info("Answer %s: %s", result.label, result.reason or f"SymPy got {result.truth}")
    return {
        "answer": result.answer,
        "final_latex": boxed_answer(result.answer),
        "label": result.label,  # verified | disagree | unchecked; only "verified" is shown to users
        "verified": result.verified,
        "truncated": result.truncated,
        "citations": [{k: d.get(k) or "" for k in SOURCE_FIELDS} for d in documents],
        "sources_available": available,
        "latency_s": round(time.perf_counter() - start, 1),
        "model": MODEL,
    }
