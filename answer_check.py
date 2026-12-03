"""Check a model's answer against SymPy, without ever losing the answer.

check_answer() labels an answer; it never changes it and never raises:
  verified    SymPy got the same answer
  disagree    SymPy got a different answer (usually because the intent was extracted wrongly)
  unchecked   SymPy could not help: unsupported, bad intent, crash, timeout, no boxed answer

SymPy runs in a child process, because a hard integral can run forever.
"""

from __future__ import annotations

import concurrent.futures as cf
import re
import threading
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass

OPERATIONS = {"derivative", "integral", "limit", "solve", "simplify", "evaluate"}
TIMEOUT_S = 30


@dataclass
class Check:
    label: str                 # verified | disagree | unchecked
    truth: str | None = None   # SymPy's answer, for logs; not shown as the answer
    reason: str | None = None  # why it is unchecked


def intent_problem(intent) -> str | None:
    """Why this intent can't be checked, or None if it can."""
    if not isinstance(intent, dict):
        return "intent is not an object"
    op = intent.get("operation")
    if op not in OPERATIONS:
        return f"operation {op!r} is not supported"
    expression = intent.get("expression")
    if not isinstance(expression, str) or not expression.strip():
        return "no expression"
    if op == "limit" and intent.get("evaluation_point") is None:
        return "limit without a point"
    if op == "integral" and (intent.get("lower_bound") is None) != (intent.get("upper_bound") is None):
        return "integral with only one bound"
    return None


def boxed_answer(text: str) -> str | None:
    """Contents of the last \\boxed{...}, matching nested braces."""
    marker = r"\boxed{"
    start = text.rfind(marker)
    if start == -1:
        return None
    begin = start + len(marker)
    depth = 1
    for i in range(begin, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[begin:i].strip() or None
    return None


def _compare(intent: dict, boxed: str) -> Check:
    """Runs in the child process."""
    import logging

    import math_verify
    import sympy as sp

    from verification import solve_with_sympy

    logging.getLogger("math_verify").setLevel(logging.ERROR)
    truth = solve_with_sympy(intent)
    text = str(truth)
    if isinstance(truth, (list, tuple, set)):  # solutions: compare as a set, so order doesn't matter
        values = list(truth)
        if not values or any(not isinstance(v, sp.Basic) for v in values):
            return Check("unchecked", text, "no usable solution list")
        truth = values[0] if len(values) == 1 else sp.FiniteSet(*values)
    if not isinstance(truth, sp.Basic):
        return Check("unchecked", text, "SymPy gave no answer")
    if truth.has(sp.nan, sp.zoo, sp.Integral, sp.Limit):
        return Check("unchecked", text, "SymPy did not finish the calculation")
    if intent["operation"] == "integral" and intent.get("lower_bound") is None:
        boxed = re.sub(r"\+\s*[cC]\b", "", boxed)  # constant of integration

    # Timeouts are off because Math-Verify's own don't work on Windows; the parent enforces one.
    parsed_truth = math_verify.parse(f"${sp.latex(truth, ln_notation=True)}$", parsing_timeout=None)
    parsed_answer = math_verify.parse(r"\boxed{" + boxed + "}", parsing_timeout=None)
    if not parsed_truth or not parsed_answer:
        return Check("unchecked", text, "an answer could not be read")
    same = math_verify.verify(parsed_truth, parsed_answer, timeout_seconds=None)
    return Check("verified" if same else "disagree", text)


_lock = threading.Lock()
_pool: cf.ProcessPoolExecutor | None = None


def _stop_pool() -> None:
    global _pool
    if _pool is not None:
        for process in list((getattr(_pool, "_processes", None) or {}).values()):
            process.terminate()
        _pool.shutdown(wait=False, cancel_futures=True)
        _pool = None


def check_answer(intent, response: str, timeout_s: float = TIMEOUT_S) -> Check:
    global _pool
    reason = intent_problem(intent)
    if reason:
        return Check("unchecked", reason=reason)
    boxed = boxed_answer(response)
    if boxed is None:
        return Check("unchecked", reason="no boxed answer")
    with _lock:  # one check at a time, so a timeout can't kill someone else's check
        try:
            if _pool is None:
                _pool = cf.ProcessPoolExecutor(max_workers=1)
            return _pool.submit(_compare, intent, boxed).result(timeout=timeout_s)
        except cf.TimeoutError:
            _stop_pool()
            return Check("unchecked", reason=f"SymPy took longer than {timeout_s} s")
        except BrokenProcessPool:
            _stop_pool()
            return Check("unchecked", reason="the SymPy process died")
        except Exception as exc:  # the check must never cost the user the answer
            return Check("unchecked", reason=f"{exc.__class__.__name__}: {exc}")
