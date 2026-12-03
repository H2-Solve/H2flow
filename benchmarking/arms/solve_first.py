"""Prototype: solve first, check second. Not part of H2flow; it tests a proposed redesign.

1. The model answers alone, with exactly the base arm's call (same prompt, options and seed).
2. The system's own intent extraction and SymPy solve the problem separately. The model never
   sees SymPy's result.
3. The model's answer is always returned. The check only sets the label (the route):
     verified    SymPy got the same answer
     disagree    SymPy got a different answer
     unchecked   SymPy could not help: unsupported, bad intent, crash, timeout, no boxed answer

The textbook step is left out: in this design it adds explanations after the answer is fixed, so
it cannot change accuracy.

The label never uses the gold answer. Comparing the two answers uses Math-Verify, as the grader
does, so parsing mistakes may be shared between the label and the grade.
"""

from __future__ import annotations

import time
from concurrent.futures.process import BrokenProcessPool

from ..datasets import Problem
from . import Arm, Attempt, RunContext
from ._system import (SYMPY_TIMEOUT_S, HarnessModel, SympyPool, SympyTimeout, Usage, load_system, patched)
from .base import ask_model

# The operations in intent_extraction_prompt.txt, apart from "unsupported"
OPERATIONS = {"derivative", "integral", "limit", "solve", "simplify", "evaluate"}


def intent_problem(intent) -> str | None:
    """Why this intent can't be checked, or None if it can."""
    if not isinstance(intent, dict):
        return "intent is not an object"
    op = intent.get("operation")
    if op not in OPERATIONS:
        return f"operation {op!r} is not supported"
    if not isinstance(intent.get("expression"), str) or not intent["expression"].strip():
        return "no expression"
    if op == "limit" and intent.get("evaluation_point") is None:
        return "limit without a point"
    return None


def check_answer(intent: dict, response: str) -> dict:
    """Runs in a child process. -> {"label", "truth" or "reason"}; the caller handles timeouts."""
    import sympy as sp

    import verification

    from ..grading import grade

    truth = verification.solve_with_sympy(intent)
    if truth is None:
        return {"label": "unchecked", "reason": "SymPy returned nothing"}
    text = str(truth)
    if isinstance(truth, (list, tuple, set)):  # solutions: compare as a set, so order doesn't matter
        values = list(truth)
        if not values or any(not isinstance(v, sp.Basic) for v in values):
            return {"label": "unchecked", "truth": text, "reason": "no usable solution list"}
        truth = values[0] if len(values) == 1 else sp.FiniteSet(*values)
    if not isinstance(truth, sp.Basic):
        return {"label": "unchecked", "truth": text, "reason": "not a SymPy expression"}
    if truth.has(sp.nan, sp.zoo, sp.Integral, sp.Limit):
        return {"label": "unchecked", "truth": text, "reason": "SymPy did not finish the calculation"}
    outcome = grade(sp.latex(truth, ln_notation=True), response)["outcome"]
    if outcome == "extraction_failure":
        return {"label": "unchecked", "truth": text, "reason": "no readable model answer"}
    return {"label": "verified" if outcome == "correct" else "disagree", "truth": text}


class SolveFirstArm(Arm):
    name = "solve_first"
    description = "prototype: base model answers, SymPy only labels the answer"

    def __init__(self):
        self._system = None
        self._pool = SympyPool(SYMPY_TIMEOUT_S)

    def setup(self, ctx: RunContext) -> dict:
        self._system = load_system()
        return {"prompt": ctx.prompt_name, "intent_temperature": self._system.temperatures["intent"],
                "sympy_timeout_s": SYMPY_TIMEOUT_S}

    def solve(self, problem: Problem, seed: int, ctx: RunContext) -> Attempt:
        attempt = ask_model(problem, seed, ctx)
        if attempt.error or attempt.truncated:
            attempt.route = "unchecked"
            attempt.extra = {"check": {"label": "unchecked", "reason": "the model gave no complete answer"}}
            return attempt

        answer_latency = attempt.latency_s
        usage, start = Usage(), time.perf_counter()
        intent, check = None, None
        try:
            extractor = HarnessModel("intent", ctx, self._system.temperatures["intent"], seed, usage, format="json")
            with patched([(self._system.verification, "extractor_llm", extractor)]):
                intent = self._system.verification.extract_math_intent(problem.problem)
            reason = intent_problem(intent)
            check = ({"label": "unchecked", "reason": reason} if reason
                     else self._pool.run(check_answer, intent, attempt.response))
        except SympyTimeout as exc:
            check = {"label": "unchecked", "reason": str(exc)}
        except BrokenProcessPool:
            self._pool.reset()
            check = {"label": "unchecked", "reason": "the SymPy process died"}
        except Exception as exc:  # the check must never cost the user the answer
            check = {"label": "unchecked", "reason": f"{exc.__class__.__name__}: {exc}"}

        attempt.route = check["label"]
        attempt.latency_s += time.perf_counter() - start
        attempt.llm_calls += len(usage.calls)
        for key in ("prompt_tokens", "completion_tokens"):
            extra_tokens, own = usage.tokens(key), getattr(attempt, key)
            setattr(attempt, key, None if own is None or extra_tokens is None else own + extra_tokens)
        attempt.extra = {"intent": intent if isinstance(intent, dict) else None, "check": check,
                         "answer_latency_s": round(answer_latency, 3), "calls": usage.calls}
        return attempt
