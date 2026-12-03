from types import SimpleNamespace

import pytest


def test_rag_uses_elasticsearch_retrieval(monkeypatch):
    import RAG.main as rag_module

    documents = [{"text": "The power rule.", "title": "Derivatives", "section": "Rules"}]
    monkeypatch.setattr(rag_module, "get_documents", lambda query, top_k, index: documents)
    monkeypatch.setattr(
        rag_module,
        "generate_answer",
        lambda value: SimpleNamespace(content=value),
    )

    result = rag_module.rag("differentiate x^2", top_k=3, index="test-index")

    assert "The power rule." in result.content


def test_format_context_includes_citation_metadata():
    from RAG.main import format_context

    context = format_context([{
        "text": "Use the power rule.",
        "book_id": "calculus-volume-1",
        "chapter": "Derivatives",
        "title": "The Basic Rules",
        "section": "The Power Rule",
    }])

    assert "calculus-volume-1 > Derivatives > The Basic Rules > The Power Rule" in context
    assert "Use the power rule." in context


DERIVATIVE = {"operation": "derivative", "expression": "x**2", "variable": "x"}


def solve(intent, answer, **kwargs):
    import RAG.main as rag_module

    return rag_module.rag_with_verification(
        "Find the derivative of x**2",
        intent_extractor=lambda question: intent,
        answer_generator=lambda prompt: answer,
        **kwargs,
    )


@pytest.mark.parametrize("intent, answer, label", [
    (DERIVATIVE, r"Work. \boxed{2x}", "verified"),
    (DERIVATIVE, r"Work. \boxed{x}", "disagree"),
    (DERIVATIVE, "The answer is 2x.", "unchecked"),
    ({"operation": "unsupported"}, r"\boxed{2x}", "unchecked"),
    ({"operation": "gcd", "expression": "4"}, r"\boxed{2}", "unchecked"),
    ({"operation": "evaluate", "expression": "1 / cos(10**\")"}, r"\boxed{2}", "unchecked"),
    ({"operation": "limit", "expression": "x", "evaluation_point": None}, r"\boxed{2}", "unchecked"),
    ({"operation": "solve", "expression": "x**2 = 4", "variable": "x"}, r"\boxed{\{2, -2\}}", "verified"),
    ({"operation": "solve", "expression": "x**2 - 4", "variable": "x"}, r"\boxed{\{-2, 3\}}", "disagree"),
    ({"operation": "integral", "expression": "2*x", "variable": "x"}, r"\boxed{x^2 + C}", "verified"),
    ("not an object", r"\boxed{2}", "unchecked"),
])
def test_the_answer_is_always_returned_and_sympy_only_labels_it(intent, answer, label):
    pytest.importorskip("math_verify")
    result = solve(intent, answer)

    assert result.answer == answer
    assert result.label == label, result
    assert result.verified == (label == "verified")


def test_the_model_is_not_shown_sympy_or_textbook_text(monkeypatch):
    import RAG.main as rag_module

    monkeypatch.setattr(rag_module, "get_documents", lambda *a, **k: pytest.fail("no retrieval expected"))
    prompts = []
    rag_module.rag_with_verification(
        "Find {x}",
        intent_extractor=lambda question: {"operation": "unsupported"},
        answer_generator=lambda prompt: prompts.append(prompt) or "answer",
    )

    assert prompts == ["Find {x}\n\nPlease reason step by step, and put your final answer within \\boxed{}.\n"]


def test_a_crashing_check_keeps_the_answer():
    def crash(*args):
        raise RuntimeError("boom")

    result = solve(DERIVATIVE, r"\boxed{2x}", checker=crash)
    assert result.answer == r"\boxed{2x}" and result.label == "unchecked" and "boom" in result.reason


def test_a_failed_intent_call_keeps_the_answer():
    import RAG.main as rag_module

    def bad_json(question):
        raise ValueError("bad JSON")

    result = rag_module.rag_with_verification("q", intent_extractor=bad_json, answer_generator=lambda p: "answer")
    assert result.answer == "answer" and result.label == "unchecked"


def test_a_cut_off_answer_is_not_checked():
    response = SimpleNamespace(content=r"\boxed{2x}", response_metadata={"done_reason": "length"})
    assert solve(DERIVATIVE, response).label == "unchecked"


def test_a_slow_sympy_call_times_out_and_the_next_check_works():
    pytest.importorskip("math_verify")
    from answer_check import check_answer

    assert "longer" in check_answer(DERIVATIVE, r"\boxed{2x}", timeout_s=0).reason
    assert check_answer(DERIVATIVE, r"\boxed{2x}").label == "verified"
