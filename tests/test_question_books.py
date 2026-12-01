"""Questions that name their own book, and the shape of the shipped question files. No Elasticsearch needed."""

import json
import os

import pytest

pytest.importorskip("elasticsearch")

from search.evaluate import run_eval  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(__file__))
BOOKS = {
    "calculus-volume-1", "algebra-and-trigonometry-2e", "precalculus-2e",
    "prealgebra-2e", "introductory-statistics-2e",
}


def hit(module_id):
    return {"module_id": module_id, "section": "", "title": "", "book_id": "b"}


def test_each_question_searches_its_own_book():
    calls = []

    def search(query, k, book=None):
        calls.append((query, book))
        return [hit("m1")]

    questions = [
        {"question": "a", "expect": ["m1"], "book": "book-one"},
        {"question": "b", "expect": ["m9"]},
    ]
    results = run_eval(questions, search, 5)
    assert calls == [("a", "book-one"), ("b", None)]
    assert [r["rank"] for r in results] == [1, None]
    assert [r["book"] for r in results] == ["book-one", None]


def test_a_search_function_without_a_book_still_works_for_unscoped_questions():
    results = run_eval([{"question": "q", "expect": ["m1"]}], lambda query, k: [hit("m1")], 5)
    assert results[0]["rank"] == 1


def load(name):
    with open(os.path.join(ROOT, "eval", name), encoding="utf-8") as f:
        return json.load(f)


def test_question_files_are_well_formed_and_do_not_overlap():
    tuning, holdout = load("questions.json"), load("holdout.json")
    for q in tuning + holdout:
        assert q["question"].strip() and q["expect"], q
        assert q["book"] in BOOKS, q
        assert all(m.startswith("m") and m[1:].isdigit() for m in q["expect"]), q
    texts = [q["question"] for q in tuning + holdout]
    assert len(texts) == len(set(texts)), "a question appears twice (or in both sets)"
    for name, rows in (("tuning", tuning), ("holdout", holdout)):
        assert {q["book"] for q in rows} == BOOKS, f"{name} questions should cover every book"