"""verification.py: intent extraction, the SymPy solver, and the parser that reads model output."""

from types import SimpleNamespace

import pytest
import sympy as sp

import verification
from verification import safe_parse, solve_with_sympy

x = sp.Symbol("x")


@pytest.mark.parametrize("text, value", [
    ("3x^2", 3 * x**2),
    ("abs(x - 2)", sp.Abs(x - 2)),
    ("sin(x)**2 + exp(-x)", sp.sin(x)**2 + sp.exp(-x)),
    ("integrate(x, (x, 0, 1))", sp.Rational(1, 2)),
    ("max(1, 2)", sp.Integer(2)),
    ("2.5*x", 2.5 * x),
    ("-oo", -sp.oo),
    ("e*pi", sp.E * sp.pi),
])
def test_safe_parse_reads_math(text, value):
    assert sp.simplify(safe_parse(text) - value) == 0 if value.is_finite is not False else safe_parse(text) == value


@pytest.mark.parametrize("text", [
    "__import__('os').system('echo hi')", "().__class__", "x.func", "x1 .args", "(x).subs(x, 1)", '"a"', "'a'",
    "`a`", "lambda: 1", "x; y", "import os", "x" * 1001,
    "1 .sort_key()", "1.0.real", "0x1.real", "(1).func", "[x for x in (1, 2)]", "f{x}", "x \\ y", "(y := 1)",
])
def test_safe_parse_rejects_anything_but_math(text):
    with pytest.raises(ValueError):
        safe_parse(text)


@pytest.mark.parametrize("text", [
    "eval(1)", "exec(1)", "open(1)", "print(1)", "input()", "globals()", "getattr(x, y)", "vars()", "S(1)", "sympify(1)",
])
def test_safe_parse_never_reaches_python_functions(text, monkeypatch):
    import builtins

    called = []
    for name in ("print", "open", "input"):
        monkeypatch.setattr(builtins, name, lambda *a, **k: called.append(a))
    try:
        result = safe_parse(text)
    except Exception:
        result = sp.Integer(0)
    assert not called and isinstance(result, sp.Basic)


@pytest.mark.parametrize("wrapper", ["sin", "Integer", "Poly", "Symbol", "kernS", "Matrix", "Tuple", "simplify", "Function"])
@pytest.mark.parametrize("printer", ["sstr", "srepr", "latex", "pycode", "python", "ccode", "pretty"])
def test_text_built_from_letters_is_not_run_as_code(wrapper, printer, capsys):
    """sin(sstr(p) + sstr(r) + ... + sstr((7,))) once ran print(7,)."""
    text = "+".join(f"{printer}({letter})" for letter in "print")
    try:
        safe_parse(f"{wrapper}({text}+{printer}((7,)))")
    except Exception:
        pass
    assert capsys.readouterr().out == ""


def test_the_parser_only_knows_names_that_return_math():
    import inspect

    for name, value in verification._MATH_NAMES.items():
        assert name == "__builtins__" or isinstance(value, sp.Basic) or value in (sp.true, sp.false)             or inspect.isclass(value) or inspect.isfunction(value), name
        assert not any(word in name.lower() for word in ("str", "repr", "latex", "code", "print", "pretty", "sympify"))


@pytest.mark.parametrize("intent, expected", [
    ({"operation": "derivative", "expression": "x**3"}, 3 * x**2),
    ({"operation": "derivative", "expression": "x**3", "order": 2}, 6 * x),
    ({"operation": "derivative", "expression": "x**3", "evaluation_point": "2"}, 12),
    ({"operation": "derivative", "expression": "x**3", "evaluation_point": "a"}, 3 * sp.Symbol("a")**2),
    ({"operation": "integral", "expression": "2*x"}, x**2),
    ({"operation": "integral", "expression": "2*x", "lower_bound": "0", "upper_bound": "3"}, 9),
    ({"operation": "integral", "expression": "exp(-x)", "lower_bound": "0", "upper_bound": "oo"}, 1),
    ({"operation": "limit", "expression": "sin(x)/x", "evaluation_point": "0"}, 1),
    ({"operation": "limit", "expression": "1/x", "evaluation_point": "0", "limit_direction": "-"}, -sp.oo),
    ({"operation": "limit", "expression": "x + 1", "evaluation_point": None}, 1),  # null means 0, not a symbol "None"
    ({"operation": "solve", "expression": "x**2 - 4"}, [-2, 2]),
    ({"operation": "solve", "expression": "x**2 = 4"}, [-2, 2]),
    ({"operation": "evaluate", "expression": "x**2", "evaluation_point": "3"}, 9),
    ({"operation": "simplify", "expression": "(x**2 - 1)/(x - 1)"}, x + 1),
    ({"operation": "unsupported", "expression": None}, None),
])
def test_solve_with_sympy(intent, expected):
    assert solve_with_sympy({"variable": "x", **intent}) == expected


def test_intent_extraction_sends_the_question_and_reads_json(monkeypatch, tmp_path):
    seen = []

    class Model:
        def invoke(self, messages):
            seen.extend(messages)
            return SimpleNamespace(content='{"operation": "derivative", "expression": "x**2"}')

    monkeypatch.setattr(verification, "extractor_llm", Model())
    monkeypatch.chdir(tmp_path)  # the prompt file must be found from any folder
    assert verification.extract_math_intent("What is 1+1?")["operation"] == "derivative"
    assert "intent extractor" in seen[0].content and "What is 1+1?" in seen[1].content


def test_both_models_use_one_context_size_so_ollama_does_not_reload():
    from RAG.main import solver_llm

    assert solver_llm.num_ctx == verification.extractor_llm.num_ctx
    assert solver_llm.model == verification.extractor_llm.model
    for model in (solver_llm, verification.extractor_llm):
        assert model.num_predict and model.client_kwargs["timeout"]  # no endless answers or waits
