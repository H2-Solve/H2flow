"""Arm D: H2flow end to end, RAG/main.py rag_with_verification() in the working tree.

What the system does per question: search for textbook passages; the model answers with them in
its prompt; then intent extraction and SymPy label that answer. The answer is always returned.
Earlier designs are in git history; their results are in RESULTS.md.

The arm runs that function unchanged. It swaps the two model objects for harness ones (see
_system.py) and records the passages. If the search fails the attempt is an error: the app would
answer without passages, but that would not measure this design. Routes are the system's labels: verified, disagree, unchecked.
"""

from __future__ import annotations

import time

from ..datasets import Problem
from . import Arm, Attempt, RunContext
from ._system import (HarnessModel, Usage, check_index, load_system, make_attempt, patched,
                      recording_retriever, system_notes)


class FullSystemArm(Arm):
    name = "full"
    description = "H2flow end to end: RAG/main.py rag_with_verification()"

    def __init__(self):
        self._system = None

    def setup(self, ctx: RunContext) -> dict:
        self._system = load_system()
        notes = system_notes(self._system, ctx, ("solver", "intent"))
        notes["top_k"] = self._system.rag.PASSAGES
        return {**notes, **check_index(), "design": "solve with passages, check second"}

    def solve(self, problem: Problem, seed: int, ctx: RunContext) -> Attempt:
        system, usage = self._system, Usage()
        temps = system.temperatures
        targets = [
            (system.rag, "solver_llm", HarnessModel("solver", ctx, temps["solver"], seed, usage)),
            (system.verification, "extractor_llm",
             HarnessModel("intent", ctx, temps["intent"], seed, usage, format="json")),
            (system.rag, "get_documents", recording_retriever(system.rag.get_documents, usage)),
        ]
        start = time.perf_counter()
        try:
            with patched(targets):
                result = system.rag.rag_with_verification(problem.problem)
        except Exception as exc:
            return make_attempt(usage, usage.last_content or "", start, route=f"{usage.phase}_error",
                                error=f"{exc.__class__.__name__}: {exc}")
        attempt = make_attempt(usage, result.answer, start, error=None, route=result.label, extra={
            "intent": result.intent, "sympy_truth": result.truth, "check_reason": result.reason})
        # the last call is the intent call; what matters is whether the answer was cut off
        attempt.truncated = usage.calls[0]["done_reason"] == "length"
        return attempt
