"""Math symbols indexed as the words people search with: the sum sign is found by "summation"."""

import re

import pytest

pytest.importorskip("elasticsearch")

from search.index import MAPPING, MATH_CHAR_FILTERS, SYMBOL_WORDS  # noqa: E402


def apply_filters(text: str) -> str:
    """Python stand-in for the Elasticsearch char filters (same simple regex syntax, same order)."""
    for pattern, replacement in MATH_CHAR_FILTERS.values():
        text = re.sub(pattern, replacement, text)
    return " ".join(text.split())


def test_the_sum_sign_becomes_sum_summation_and_sigma():
    out = apply_filters("\u2211_(i=1)^n i")
    assert all(word in out.split() for word in ("sum", "summation", "sigma"))
    assert "sum summation sigma _(i=1)" in out
    assert apply_filters("\u03a3x").split()[:3] == ["sum", "summation", "sigma"]


def test_other_symbols_and_greek_letters_become_words():
    assert apply_filters("\u03c0r^2") == "pi r squared"
    assert apply_filters("\u03bc and \u03c3") == "mu and sigma"
    assert apply_filters("\u03c7^2") == "chi squared"
    assert apply_filters("x\u22643") == "x less than or equal to 3"
    assert apply_filters("3\u00d74") == "3 times 4"
    assert apply_filters("20%") == "20 percent"
    assert apply_filters("90\u00b0") == "90 degrees"
    assert apply_filters("\u222bf(x)dx").startswith("integral f(x)dx")
    assert apply_filters("x\u2192\u221e") == "x approaches infinity"


def test_plain_text_and_the_older_rewrites_are_unchanged():
    assert apply_filters("derivative of x^2") == "derivative of x squared"
    assert apply_filters("2^(t/4) and 10^25") == "2^(t/4) and 10^25"
    assert apply_filters("plain words only") == "plain words only"


def test_every_symbol_has_a_filter_used_by_the_analyzer():
    analysis = MAPPING["settings"]["analysis"]
    assert set(analysis["analyzer"]["math_text"]["char_filter"]) == set(analysis["char_filter"])
    assert {f"symbol_{ord(ch):04x}" for ch in SYMBOL_WORDS} <= set(analysis["char_filter"])
    assert "books" in MAPPING["mappings"]["properties"]


def test_elasticsearch_accepts_and_finds_symbols(review_index):
    client, index = review_index
    tokens = [t["token"] for t in client.indices.analyze(
        index=index, analyzer="math_text", text="\u2211_(i=1)^n i \u03c3 \u03c0 5%")["tokens"]]
    for word in ("sum", "summation", "sigma", "pi", "percent"):
        assert word in tokens, (word, tokens)
    client.index(index=index, id="1", document={"text": "Evaluate \u2211_(i=1)^5 i and \u03c0r^2 at 5%."}, refresh=True)
    for query in ("summation", "sigma notation", "pi", "percent", "\u2211"):
        res = client.search(index=index, query={"match": {"text": query}})
        assert res["hits"]["total"]["value"] == 1, query