"""Build calculus_v2: 200 single-answer Calculus I/II problems from UGMathBench (ICLR 2025, GPL-3.0).

  python -m benchmarking.data.build_calculus_v2            # rebuild .cache/calculus_v2.jsonl
  python -m benchmarking.data.build_calculus_v2 --choose   # choose the ids again (changes the benchmark)

The problem text is downloaded, never committed (license). What is committed is the list of
chosen ids (calculus_v2_ids.txt); the source file is pinned by revision and sha256.

Kept: version 1 of problems with one blank whose answer is a number or an expression.
Dropped: graph/table/estimate wording, and answer keys that can't be read reliably.
The 50 problems of the first trial (calculus_v2_trial_ids.txt) were used to tune the grader, so
they are never in the set.

Extra fields for grading.py: `key` (the answer key as written) and `plus_constant` (the problem
prints "+ C" after the blank).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import sympy as sp
from sympy.core.function import AppliedUndef
from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application, parse_expr,
                                        standard_transformations)

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / ".cache"
REVISION = "8ab16f0c131a9b3b52195e64175cb5a8f3881bbf"
SHA256 = "d2188875e7a441732bafab1f7f27d261dadab2202ffa18fd772b32d16e62f443"
URL = ("https://huggingface.co/datasets/UGMathBench/ugmathbench/resolve/{}/data/"
       "Calculus_-_single_variable.json")
SOURCE = CACHE / "ugmathbench_calculus_single.json"
OUT = CACHE / "calculus_v2.jsonl"
IDS = HERE / "calculus_v2_ids.txt"
TRIAL_IDS = HERE / "calculus_v2_trial_ids.txt"
SIZE, SEED = 200, 20261203
PREFIX = "Calculus_-_single_variable_"

_WORDING = re.compile(r"graph|table|figure|sketch|plot|diagram|select|choose|which of|true or false|calculator|"
                      r"estimate|approximat|enter |type |webwork|tabular|\\begin\{array\}|click|picture|"
                      r"above problem|numerically", re.I)
_PLUS_C = re.compile(r"\[ANS\][\s$]*\+[\s$]*C\b")
_INDEFINITE = re.compile(r"(?:evaluate|calculate|find|compute)[^.]*(?:integral)?[^.]*\.?\s*\$?\s*\\int\s*(?![_^\\s]*[_^])", re.I)
_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_NAMES = {"e": sp.E, "pi": sp.pi, "ln": sp.log, "arctan": sp.atan, "arcsin": sp.asin, "arccos": sp.acos,
          "arcsec": sp.asec, "abs": sp.Abs}
# Read by hand and left out, because the key would mark a correct answer wrong.
EXCLUDED = {
    "ug-0228": "answer is almost 0 (0.5^90), so the grader accepts nearly anything",
    "ug-0627": "problem text has an unrelated message in it",
    "ug-0283": "asks for a velocity; the sign convention is not stated",
    "ug-0667": "key uses a rounded whole number (128968)",
    "ug-0679": "problem text is garbled",
    "ug-0782": "key is rounded to 3 digits without saying so",
    "ug-0796": "key is rounded down to a whole number without saying so",
    "ug-0860": "key is a partial sum (11.9999998); the question asks for the sum",
    "ug-0933": "general term of a series; correct forms differ between whole numbers",
}
_GREEK = {"theta", "alpha", "beta", "phi", "omega", "rho", "lambda"}


def parse_key(key: str) -> sp.Expr:
    """The answer key (calculator syntax) as SymPy. Raises ValueError if it can't be read safely."""
    if "\\" in key or "=" in key or re.search(r"[A-Z]{2,}|\blog\b|\)\s*d[a-z]\b", key):
        raise ValueError("not plain calculator syntax")  # also DNE/INF, log (base unclear) and "(...)dx"
    expr = parse_expr(key.replace("{", "(").replace("}", ")").replace("[", "(").replace("]", ")"),
                      local_dict=dict(_NAMES), transformations=_TRANSFORMS)
    if not isinstance(expr, sp.Expr) or expr.has(sp.nan, sp.zoo, AppliedUndef):
        raise ValueError("not an expression")
    for s in expr.free_symbols:
        if len(s.name) != 1 and s.name not in _GREEK:
            raise ValueError(f"unknown name {s.name}")
    return expr


def reads_back(expr: sp.Expr, latex: str) -> bool:
    """True when the grader reads the LaTeX gold as the same formula as the key (not just as text)."""
    from ..grading import parse_gold
    from ..key_grading import same_formula

    # Math-Verify lowercases names, so two names differing only in case can't be told apart
    lower = {s: sp.Symbol(s.name.lower()) for s in expr.free_symbols}
    if len(set(lower.values())) != len(lower):
        return False
    parsed = [p for p in parse_gold(latex) if isinstance(p, sp.Expr)]
    return bool(parsed) and same_formula(expr.subs(lower), parsed[0], 1e-6, False)


def to_row(r: dict) -> dict | None:
    """One UGMathBench record in our format, or None when it isn't usable."""
    if r["answer_type_v1"] not in (["NV"], ["EX"]) or r["id"].replace(PREFIX, "ug-") in EXCLUDED:
        return None
    text = r["problem_v1"]
    if text.count("[ANS]") != 1 or _WORDING.search(text):
        return None
    key = r["answer_v1"][0]
    constant = re.compile(r"\+\s*C\s*$")
    plus_constant = bool(constant.search(key) or _PLUS_C.search(text) or _INDEFINITE.search(text))
    try:
        expr = parse_key(constant.sub("", key))
    except Exception:
        return None
    # a name such as "a" in the key must be in the problem, or it was misread
    if any(s.name not in text for s in expr.free_symbols):
        return None
    latex = sp.latex(expr, ln_notation=True, inv_trig_style="full")
    if not reads_back(expr, latex):
        return None
    return {
        "id": r["id"].replace(PREFIX, "ug-"),
        "problem": text.replace("[ANS]", "____"),
        "answer_latex": latex,
        "key": key,
        "plus_constant": plus_constant and bool(expr.free_symbols),
        "topic": r["topic"], "level": r["level"], "answer_type": r["answer_type_v1"][0],
        "source": "UGMathBench",
    }


def read_source() -> list[dict]:
    if not SOURCE.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = SOURCE.with_suffix(".part")
        url = URL.format(REVISION)
        print(f"downloading UGMathBench from {url}")
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(SOURCE)
    raw = SOURCE.read_bytes()
    found = hashlib.sha256(raw).hexdigest()
    if found != SHA256:
        raise SystemExit(f"{SOURCE} has changed (sha256 {found}); delete it to download the pinned version")
    return json.loads(raw.decode("utf-8"))


def read_ids(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").split()


def choose(rows: list[dict]) -> list[str]:
    trial = set(read_ids(TRIAL_IDS))
    by_topic = defaultdict(list)
    for r in rows:
        if r["id"] not in trial:
            by_topic[r["topic"]].append(r["id"])
    total = sum(map(len, by_topic.values()))
    quota = {t: SIZE * len(v) // total for t, v in by_topic.items()}
    remainder = sorted(by_topic, key=lambda t: (-(SIZE * len(by_topic[t]) % total), t))
    for t in remainder[:SIZE - sum(quota.values())]:
        quota[t] += 1
    rng = random.Random(SEED)
    return sorted(i for t in sorted(by_topic) for i in rng.sample(by_topic[t], quota[t]))


def build(choose_again: bool = False) -> Path:
    rows = [x for x in map(to_row, read_source()) if x]
    if choose_again:
        IDS.write_text("\n".join(choose(rows)) + "\n", encoding="utf-8")
    by_id = {r["id"]: r for r in rows}
    ids = read_ids(IDS)
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise SystemExit(f"calculus_v2 problems no longer usable: {missing}")
    OUT.write_bytes("".join(json.dumps(by_id[i]) + "\n" for i in ids).encode("utf-8"))
    print(f"{OUT}: {len(ids)} of {len(rows)} usable problems", dict(Counter(by_id[i]["topic"] for i in ids)))
    return OUT


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--choose", action="store_true", help="choose the ids again")
    build(ap.parse_args().choose)
