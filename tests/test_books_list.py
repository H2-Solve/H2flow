"""A passage shared by several books: books list, --book / --exclude, and the book filter."""

import os
import shutil

import pytest

pytest.importorskip("elasticsearch")

from search.bundle import collect_chunks, outline_lines  # noqa: E402
from search.index import bulk_index  # noqa: E402
from search.retrieve import build_query, get_documents  # noqa: E402
from search.schemas import Chunk  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")

COLLECTION = """<col:collection xmlns="http://cnx.rice.edu/collxml" xmlns:md="http://cnx.rice.edu/mdml" xmlns:col="http://cnx.rice.edu/collxml">
  <metadata mdml-version="0.5"><md:title>Book {slug}</md:title><md:slug>{slug}</md:slug></metadata>
  <col:content>{modules}</col:content></col:collection>"""

# a-book: m53472 | b-book: m53472, m53481 | c-book: m53481  (b shares one module with each of the others)
BOOKS = {"a-book": ["m53472"], "b-book": ["m53472", "m53481"], "c-book": ["m53481"]}


@pytest.fixture
def shared_bundle(tmp_path):
    (tmp_path / "collections").mkdir()
    for slug, modules in BOOKS.items():
        listed = "".join(f'<col:module document="{m}" />' for m in modules)
        (tmp_path / "collections" / f"{slug}.collection.xml").write_text(
            COLLECTION.format(slug=slug, modules=listed), encoding="utf-8")
    for module_id in ("m53472", "m53481"):
        d = tmp_path / "modules" / module_id
        d.mkdir(parents=True)
        shutil.copy(os.path.join(FIXTURES, f"{module_id}.cnxml"), d / "index.cnxml")
    return str(tmp_path)


def labels(chunks):
    """module id -> (book_id, books) , which must be the same for every chunk of a module."""
    seen = {}
    for c in chunks:
        seen.setdefault(c.module_id, set()).add((c.book_id, tuple(c.books)))
    assert all(len(v) == 1 for v in seen.values())
    return {m: next(iter(v)) for m, v in seen.items()}


def test_every_chunk_lists_all_books_that_contain_its_module(shared_bundle):
    chunks, _ = collect_chunks(shared_bundle)
    assert labels(chunks) == {
        "m53472": ("a-book", ("a-book", "b-book")),
        "m53481": ("b-book", ("b-book", "c-book")),
    }


def test_selecting_one_book_labels_it_primary_but_keeps_the_full_list(shared_bundle):
    chunks, _ = collect_chunks(shared_bundle, "c-book")
    assert labels(chunks) == {"m53481": ("c-book", ("b-book", "c-book"))}
    chunks, _ = collect_chunks(shared_bundle, "b-book")
    assert labels(chunks)["m53472"] == ("b-book", ("a-book", "b-book"))


def test_loading_books_one_at_a_time_gives_the_same_lists(shared_bundle):
    together = labels(collect_chunks(shared_bundle)[0])
    separate = {}
    for slug in BOOKS:
        for module_id, (_, books) in labels(collect_chunks(shared_bundle, slug)[0]).items():
            assert books == together[module_id][1]
            separate[module_id] = books
    assert set(separate) == set(together)


def test_exclude_leaves_a_book_out_and_relabels_its_shared_modules(shared_bundle):
    chunks, report = collect_chunks(shared_bundle, exclude=["a-book"])
    assert list(report.per_book) == ["b-book", "c-book"]
    assert labels(chunks)["m53472"] == ("b-book", ("a-book", "b-book"))
    chunks, _ = collect_chunks(shared_bundle, exclude=["b-book"])
    assert labels(chunks) == {
        "m53472": ("a-book", ("a-book", "b-book")),
        "m53481": ("c-book", ("b-book", "c-book")),
    }


def test_exclude_mistakes_are_reported(shared_bundle):
    with pytest.raises(ValueError, match="unknown book.*nope.*available: a-book, b-book, c-book"):
        collect_chunks(shared_bundle, exclude=["nope"])
    with pytest.raises(ValueError, match="both selected and excluded"):
        collect_chunks(shared_bundle, "a-book", exclude=["a-book"])
    with pytest.raises(ValueError, match="every book"):
        collect_chunks(shared_bundle, exclude=list(BOOKS))


def test_outline_respects_exclude(shared_bundle):
    text = "\n".join(outline_lines(shared_bundle, exclude=["b-book"]))
    assert "a-book" in text and "c-book" in text and "b-book  (" not in text


def test_chunk_document_carries_the_books_list():
    doc = Chunk("a-book", "m1", "T", books=["a-book", "b-book"]).to_es_doc()
    assert doc["books"] == ["a-book", "b-book"]


def test_book_filter_wraps_the_query_without_changing_the_default():
    assert build_query("x") == {"match": {"text": "x"}}
    assert build_query("x", book="b-book") == {
        "bool": {"must": {"match": {"text": "x"}}, "filter": [{"term": {"books": "b-book"}}]}
    }
    both = build_query("x", demote=0.5, book="b-book")
    assert "boosting" in both["bool"]["must"] and both["bool"]["filter"] == [{"term": {"books": "b-book"}}]


def test_book_filter_finds_a_shared_passage_under_each_of_its_books(review_index):
    client, index = review_index
    text = "The derivative of the function."
    bulk_index(client, [
        Chunk("a-book", "m1", "T", "S", text, [], "osbooks", "", ["a-book", "b-book"]),
        Chunk("c-book", "m2", "T", "S", text, [], "osbooks", "", ["c-book"]),
    ], index=index)
    client.indices.refresh(index=index)
    both = get_documents("derivative", index=index, es=client)
    assert {h["module_id"] for h in both} == {"m1", "m2"}
    assert [h["module_id"] for h in get_documents("derivative", index=index, es=client, book="b-book")] == ["m1"]
    assert [h["module_id"] for h in get_documents("derivative", index=index, es=client, book="c-book")] == ["m2"]
    assert get_documents("derivative", index=index, es=client, book="a-book")[0]["books"] == ["a-book", "b-book"]
    assert get_documents("derivative", index=index, es=client, book="zzz") == []