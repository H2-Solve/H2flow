"""ui/connector.py and the page, without a real model or Elasticsearch."""

import re
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

import RAG.main as rag
import ui.connector as services
from RAG.main import VerifiedAnswer
from ui.connector import app

PAGE = Path(__file__).resolve().parents[1] / "ui" / "H2Solve_v2_0.html"
DOC = {"book_id": "calculus-volume-1", "module_id": "m1", "chapter": "Derivatives", "title": "Rules",
       "section": "Power Rule", "excerpt": "Use the power rule.", "text": "long text", "score": 1.0}


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def pipeline(monkeypatch):
    """Fake sources and answer; change them through the returned dict."""
    state = {"documents": [DOC], "result": VerifiedAnswer(r"Work. \boxed{2x}", "verified", truth="2*x"), "asked": [], "given": []}

    def find_sources(question, top_k):
        if isinstance(state["documents"], Exception):
            raise state["documents"]
        return state["documents"][:top_k]

    def answer(question, documents):
        state["asked"].append(question)
        state["given"].append(documents)
        if isinstance(state["result"], Exception):
            raise state["result"]
        return state["result"]

    monkeypatch.setattr(services, "find_sources", find_sources)
    monkeypatch.setattr(rag, "rag_with_verification", answer)
    return state


def ask(client, **body):
    return client.post("/api/rag", json={"question": "Differentiate x^2", **body})


def test_answer_with_label_and_sources(client, pipeline):
    data = ask(client, question="  Differentiate x^2  ").json()
    assert pipeline["asked"] == ["Differentiate x^2"]
    assert pipeline["given"] == [[DOC]]  # the sources shown are the passages the model got
    assert data["model"] == "gemma3:4b"
    assert data["answer"] == r"Work. \boxed{2x}" and data["final_latex"] == "2x"
    assert data["verified"] is True and data["label"] == "verified"
    assert data["citations"] == [{k: DOC[k] for k in ("book_id", "module_id", "chapter", "title", "section", "excerpt")}]
    assert data["sources_available"] is True and data["truncated"] is False


@pytest.mark.parametrize("label", ["disagree", "unchecked"])
def test_unverified_answers_are_returned_unchanged(client, pipeline, label):
    pipeline["result"] = VerifiedAnswer("The answer is 5.", label, truth="SECRET-SYMPY", reason="why")
    response = ask(client)
    data = response.json()
    assert data["answer"] == "The answer is 5." and data["verified"] is False and data["label"] == label
    assert data["final_latex"] is None
    assert "SECRET-SYMPY" not in response.text  # SymPy's result is for logs, not for users


def test_a_search_outage_does_not_cost_the_answer(client, pipeline):
    pipeline["documents"] = ConnectionError("private host name")
    response = ask(client)
    data = response.json()
    assert response.status_code == 200 and data["verified"] is True
    assert data["citations"] == [] and data["sources_available"] is False
    assert "private" not in response.text
    assert pipeline["given"] == [[]]


def test_no_matching_sources_is_not_an_outage(client, pipeline):
    pipeline["documents"] = []
    data = ask(client).json()
    assert data["citations"] == [] and data["sources_available"] is True


def test_sources_with_missing_fields(client, pipeline):
    pipeline["documents"] = [{"text": "t", "title": None}]
    assert ask(client).json()["citations"][0]["title"] == ""


def test_cut_off_answers_say_so(client, pipeline):
    pipeline["result"] = VerifiedAnswer("half an", "unchecked", truncated=True)
    assert ask(client).json()["truncated"] is True


@pytest.mark.parametrize("error", services.MODEL_ERRORS)
def test_model_failure_is_a_safe_503(client, pipeline, error):
    pipeline["result"] = error("private details")
    response = ask(client)
    assert response.status_code == 503 and "private" not in response.text


def test_programming_errors_are_not_hidden_as_outages(pipeline):
    pipeline["result"] = KeyError("bug")
    with TestClient(app, raise_server_exceptions=False) as client:
        assert ask(client).status_code == 500


def test_ollama_really_being_down_is_a_503(client, monkeypatch):
    """The real ChatOllama against a closed port, so a new kind of error is noticed."""
    from langchain_ollama import ChatOllama

    monkeypatch.setattr(services, "find_sources", lambda *a: [])
    monkeypatch.setattr(rag, "solver_llm", ChatOllama(model="gemma3:4b", base_url="http://127.0.0.1:9"))
    assert ask(client).status_code == 503


def test_elasticsearch_not_answering_fails_fast(monkeypatch):
    """A server that accepts the connection and never replies."""
    import socket

    with socket.create_server(("127.0.0.1", 0)) as server:
        monkeypatch.setenv("H2FLOW_ES_URL", f"http://127.0.0.1:{server.getsockname()[1]}")
        start = time.perf_counter()
        with pytest.raises(Exception):
            services.find_sources("q", 5)
        assert time.perf_counter() - start < services.SOURCES_TIMEOUT_S + 5


def test_sources_use_the_search_settings(monkeypatch):
    seen = {}

    def search(query, top_k, index, es, skip_low_value):
        seen.update(query=query, top_k=top_k, index=index, skip_low_value=skip_low_value)
        return [DOC]

    monkeypatch.setenv("H2FLOW_ES_INDEX", "my-index")
    monkeypatch.setattr(rag, "retrieve_documents", search)
    assert services.find_sources("q", 3) == [DOC]
    assert seen == {"query": "q", "top_k": 3, "index": "my-index", "skip_low_value": True}


@pytest.mark.parametrize("payload", [
    {}, {"question": ""}, {"question": "   "}, {"question": "x" * 4001},
    {"question": 123}, {"question": "x", "top_k": 0},
    {"question": "x", "top_k": 6},
])
def test_invalid_input(client, payload):
    assert client.post("/api/rag", json=payload).status_code == 422


# ---------- the base answer, the status light and the page ----------

@pytest.fixture
def connector(client):
    return client


def test_the_page_may_call_it_from_disk(connector, pipeline):
    response = connector.post("/api/rag", json={"question": "q"}, headers={"Origin": "null"})
    assert response.json()["verified"] is True
    assert response.headers["access-control-allow-origin"] == "*"  # the page is opened from disk


def test_connector_base_answer(connector, monkeypatch):
    import ui.connector
    from types import SimpleNamespace

    class Fake:
        def __init__(self, **kwargs): pass

        def chat(self, model, messages, options):
            assert "What is 2+2?" in messages[0]["content"]
            return SimpleNamespace(content=r"\boxed{4}", latency_s=1.23, truncated=False)

    monkeypatch.setattr(ui.connector, "OllamaClient", Fake)
    data = connector.post("/api/base", json={"question": "What is 2+2?", "categories": ["algebra"]}).json()
    assert data == {"answer": r"\boxed{4}", "final_latex": "4", "latency_s": 1.2, "truncated": False}


def test_connector_reports_ollama_down(connector, monkeypatch):
    import ui.connector

    monkeypatch.setattr(ui.connector, "OLLAMA_URL", "http://127.0.0.1:9")
    assert connector.get("/api/model").status_code == 503
    assert connector.post("/api/base", json={"question": "q"}).status_code == 503


def test_the_page_calls_endpoints_and_reads_fields_that_exist(connector, pipeline):
    page = PAGE.read_text(encoding="utf-8")
    paths = connector.get("/openapi.json").json()["paths"]
    called = set(re.findall(r"postJSON\('([^']+)'", page)) | set(re.findall(r"API_BASE \+ '([^']+)'", page))
    assert called == {"/api/model", "/api/base", "/api/rag"} and called <= paths.keys()
    rag_call = page[page.index("postJSON('/api/rag'"):page.index("await Promise.all")]
    assert set(re.findall(r"data\.(\w+)", rag_call)) <= ask(connector).json().keys()


def test_the_page_claims_verification_only_when_sympy_agreed():
    page = PAGE.read_text(encoding="utf-8")
    assert "setRagVerified(data.verified === true)" in page
    assert "useState(true)" not in page  # nothing starts out verified
    for old in ("FINAL_ANSWER", "Not verified"):
        assert old not in page


def test_the_launcher_never_replaces_an_existing_textbook_index():
    """It once rebuilt the index because Elasticsearch was still loading and the count failed."""
    launcher = (PAGE.parent / "start.ps1").read_text(encoding="utf-8")
    assert "--reset" not in launcher
    assert "wait_for_status=yellow" in launcher and "-ne 404" in launcher


def test_the_launcher_loads_every_calculus_book():
    launcher = (PAGE.parent / "start.ps1").read_text(encoding="utf-8")
    assert "search.index --bundle $bundle |" in launcher  # no --book: all of them
    for volume in (1, 2, 3):
        assert f"'calculus-volume-{volume}'" in launcher
