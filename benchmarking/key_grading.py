"""Second look at answers Math-Verify rejects, for sets whose answers come from a homework key.

Used only for problems that carry a `key` (calculus_v2). MATH-500 and calculus v1 are unaffected.
It accepts an answer that:
  - equals the key as a formula, even if written "s(t) = ..." (compared at several points);
  - differs from it only by a constant, when the problem prints "+ C" after the blank;
  - rounds to the key, or is the key correctly rounded.

Rounding is strict: a decimal key counts as rounded only if it has at least 5 significant digits
(27.76 and 0.2 are taken as exact), and a rounded answer needs at least 4. "Close" is not enough.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

import sympy as sp

MIN_KEY_DIGITS = 5
MIN_ANSWER_DIGITS = 4
POINTS = ("0.37", "0.83", "1.29", "2.17", "3.61")
_DECIMAL = re.compile(r"[-+]?\d*\.\d+(?:[eE][-+]?\d+)?")


def significant_digits(text: str) -> int:
    return len(re.sub(r"[eE].*$", "", text).lstrip("+-").replace(".", "").lstrip("0"))


def _rounds_to(value, shown: str) -> bool:
    """True when `value` rounds to the decimal `shown`, at the digits shown."""
    try:
        target = Decimal(shown)
        half = Decimal(5).scaleb(target.as_tuple().exponent - 1)
        return abs(Decimal(str(sp.N(value, 25))) - target) <= half * Decimal("1.000001")
    except (InvalidOperation, ValueError, TypeError):
        return False


def _value(expr, point: str | None, symbols):
    v = sp.N(expr.subs({s: sp.Rational(point) + i * sp.Rational(1, 7) for i, s in enumerate(symbols)})
             if symbols else expr, 25)
    # an integral SymPy leaves unsolved counts as a number but has no value
    if v.has(sp.nan, sp.zoo, sp.oo) or not all(part.is_Number for part in v.as_real_imag()):
        raise ValueError("no value here")
    return v


def _by_name(expr):
    return expr.subs({s: sp.Symbol(s.name.lower()) for s in expr.free_symbols})  # Math-Verify lowercases


def _exact_constants(expr):
    """Keys may spell e or pi as a 15-digit decimal; inside a large power that rounding is visible."""
    return expr.xreplace({f: c for f in expr.atoms(sp.Float) for c in (sp.E, sp.pi)
                          if abs(f - sp.N(c, 25)) < sp.Float("1e-14")})


def same_formula(gold, answer, tolerance: float, up_to_constant: bool) -> bool:
    gold, answer = _by_name(gold), _by_name(answer)
    c = sp.Symbol("c")
    if up_to_constant and c not in gold.free_symbols:
        answer = answer.subs(c, 0)
    symbols = sorted(gold.free_symbols | answer.free_symbols, key=lambda s: s.name)
    pairs = []
    for point in POINTS:
        try:
            pairs.append((_value(gold, point, symbols), _value(answer, point, symbols)))
        except (ValueError, TypeError, ZeroDivisionError, AttributeError):
            continue
    if len(pairs) < (3 if symbols else 1):
        return False
    shift = pairs[0][1] - pairs[0][0] if up_to_constant else 0
    return all(abs(a - shift - g) <= tolerance * max(abs(g), sp.Float("1e-12")) for g, a in pairs)


def _expression(parsed):
    if isinstance(parsed, sp.Equality):  # "s(t) = ..."
        parsed = parsed.rhs
    if isinstance(parsed, (sp.FiniteSet, sp.Tuple)) and len(parsed.args) == 1:
        parsed = parsed.args[0]
    return parsed if isinstance(parsed, sp.Expr) else None


def matches_key(gold_parsed: list, answer_parsed: list, meta: dict, answer_text: str) -> bool:
    gold = next((e for e in map(_expression, gold_parsed) if e is not None), None)
    answer = next((e for e in map(_expression, answer_parsed) if e is not None), None)
    if gold is None or answer is None:
        return False
    gold = _exact_constants(gold)
    key = str(meta["key"]).strip()
    key_decimals = _DECIMAL.findall(key)
    plus_constant = bool(meta.get("plus_constant"))

    if not gold.free_symbols and not plus_constant:
        if answer.free_symbols:
            return False
        if same_formula(gold, answer, 1e-12, False):
            return True
        if _DECIMAL.fullmatch(key) and significant_digits(key) >= MIN_KEY_DIGITS and _rounds_to(answer, key):
            return True
        shown = answer_text.replace(",", "").replace("$", "").strip()
        if _DECIMAL.fullmatch(shown) and significant_digits(shown) >= MIN_ANSWER_DIGITS and _rounds_to(gold, shown):
            return True
        if _DECIMAL.fullmatch(key):
            return False

    # a formula or sum with rounded decimals in it: as close as its least precise decimal allows
    digits = [significant_digits(d) for d in key_decimals if significant_digits(d) >= MIN_KEY_DIGITS]
    tolerance = 10.0 ** (1 - min(digits)) if digits else 1e-9
    return same_formula(gold, answer, tolerance, plus_constant)
