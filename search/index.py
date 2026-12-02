"""Create index + bulk-load chunks (mirrors elastic_example/bonsai_load.py).

Usage:
  python -m search.index --bundle /path/to/osbooks-calculus-bundle --list-books
  python -m search.index --bundle /path/to/osbooks-calculus-bundle --book calculus-volume-1 --outline
  python -m search.index --bundle /path/to/osbooks-calculus-bundle --book calculus-volume-1
  python -m search.index --bundle /path/to/osbooks-calculus-bundle   # every book in the bundle
  python -m search.index --bundle /path/to/osbooks-prealgebra-bundle --exclude healthcare-foundations
  python -m search.index --fixtures  # index the 2 test fixtures only
"""

from __future__ import annotations

import argparse
import os
import sys

from elasticsearch import Elasticsearch, helpers
from elasticsearch.exceptions import ApiError

from .bundle import collect_chunks, outline_lines, read_bundle
from .parse_osbooks import parse_cnxml_file

INDEX_NAME = "textbook-chunks"

# Text search should see math the way people say it: x^2 -> "x squared", sqrt( -> "square root",
# f' -> "f prime". These rewrites run only inside Elasticsearch's analyzer, for indexing and for
# queries alike; the stored text that the LLM reads is not changed.
MATH_CHAR_FILTERS = {
    "math_squared": (r"\^2(?![0-9]|\.[0-9])", " squared "),
    "math_cubed": (r"\^3(?![0-9]|\.[0-9])", " cubed "),
    "math_sqrt": (r"sqrt\(", " square root "),
    "math_prime": ("\u2032", " prime "),
}

# Symbols the tokenizer would throw away (or letters nobody types) are indexed as the words people
# search with: "sigma notation" finds a chunk that only has the sum sign. Same rule as above: the
# stored text is unchanged. Capital and small Greek letters are separate entries because these
# rewrites run before lowercasing.
SYMBOL_WORDS = {
    "\u2211": "sum summation sigma",       # sum sign
    "\u03a3": "sum summation sigma",       # capital sigma
    "\u03c3": "sigma",                     # small sigma (standard deviation)
    "\u220f": "product",                   # product sign
    "\u222b": "integral",
    "\u221e": "infinity",
    "\u2202": "partial",
    "\u221a": "square root",
    "\u2264": "less than or equal to",
    "\u2265": "greater than or equal to",
    "\u2260": "not equal to",
    "\u2248": "approximately",
    "\u00b1": "plus or minus",
    "\u2208": "element of",
    "\u222a": "union",
    "\u2229": "intersection",
    "\u2220": "angle",
    "\u00b0": "degrees",
    "\u2192": "approaches",
    "\u00d7": "times",
    "\u00f7": "divided by",
    "%": "percent",
    "\u03c0": "pi", "\u03b8": "theta", "\u03bc": "mu", "\u03b1": "alpha", "\u03b2": "beta",
    "\u03b3": "gamma", "\u03b4": "delta", "\u0394": "delta", "\u03b5": "epsilon", "\u03bb": "lambda",
    "\u03c1": "rho", "\u03c6": "phi", "\u03c7": "chi", "\u03c9": "omega",
}
MATH_CHAR_FILTERS.update({f"symbol_{ord(ch):04x}": (ch, f" {words} ") for ch, words in SYMBOL_WORDS.items()})

ANALYSIS = {
    "char_filter": {
        name: {"type": "pattern_replace", "pattern": pattern, "replacement": replacement}
        for name, (pattern, replacement) in MATH_CHAR_FILTERS.items()
    },
    "analyzer": {
        "math_text": {
            "type": "custom",
            "tokenizer": "standard",
            "char_filter": list(MATH_CHAR_FILTERS),
            "filter": ["lowercase"],
        }
    },
}

MAPPING = {
    "settings": {"analysis": ANALYSIS},
    "mappings": {
        "properties": {
            "book_id": {"type": "keyword"},
            "module_id": {"type": "keyword"},
            "title": {"type": "text"},
            "section": {"type": "text"},
            "chapter": {"type": "text"},
            "books": {"type": "keyword"},
            "text": {"type": "text", "analyzer": "math_text"},
            "equations": {"type": "text"},
            "source": {"type": "keyword"},
            "excerpt": {"type": "text"},
        }
    },
}


def get_client(url: str | None = None) -> Elasticsearch:
    # No auth: matches docker run with xpack.security.enabled=false.
    return Elasticsearch(url or os.environ.get("H2FLOW_ES_URL") or "http://localhost:9201")


def add_connection_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--es-url", help="Elasticsearch URL (default: H2FLOW_ES_URL or http://localhost:9201)")
    parser.add_argument("--index", default=INDEX_NAME, help="Elasticsearch index name")


def create_index(es: Elasticsearch, index: str = INDEX_NAME, reset: bool = False) -> None:
    if reset and es.indices.exists(index=index):
        es.indices.delete(index=index)
    if not es.indices.exists(index=index):
        try:
            es.indices.create(
                index=index,
                settings=MAPPING["settings"],
                mappings=MAPPING["mappings"],
            )
        except ApiError as exc:
            details = getattr(exc, "body", None) or str(exc)
            raise RuntimeError(
                f"Unable to create Elasticsearch index {index!r}: {details}"
            ) from exc


def build_actions(chunks, index: str = INDEX_NAME) -> list[dict]:
    """One bulk action per chunk, with a stable _id ("<module_id>:<n>").

    Stable IDs mean re-running the loader replaces chunks instead of adding
    copies. A module shared by two books is stored once. If you change the
    parser or chunker, use --reset: leftover higher-numbered chunks from an
    older run would otherwise stay behind.
    """
    counters: dict[str, int] = {}
    actions = []
    for c in chunks:
        n = counters.get(c.module_id, 0)
        counters[c.module_id] = n + 1
        actions.append({"_op_type": "index", "_index": index, "_id": f"{c.module_id}:{n}", **c.to_es_doc()})
    return actions


def bulk_index(es: Elasticsearch, chunks, index: str = INDEX_NAME) -> int:
    actions = build_actions(chunks, index)
    indexed, errors = helpers.bulk(
        es,
        actions,
        raise_on_error=False,
        raise_on_exception=True,
    )
    if errors:
        first = errors[0]
        raise RuntimeError(
            f"Elasticsearch rejected {len(errors)} documents while indexing "
            f"{index!r}; first error: {first}"
        )
    return indexed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default=None, help="path to a cloned osbooks-*-bundle")
    ap.add_argument("--book", default=None, help="slug of one book in the bundle (default: all books)")
    ap.add_argument("--exclude", default=None, help="comma-separated slugs of books to leave out of a --bundle load")
    ap.add_argument("--list-books", action="store_true", help="show the books in --bundle and exit")
    ap.add_argument("--outline", action="store_true", help="print chapter > module id + title and exit")
    ap.add_argument("--fixtures", action="store_true")
    ap.add_argument("--reset", action="store_true")
    add_connection_arguments(ap)
    args = ap.parse_args()
    exclude = [s.strip() for s in (args.exclude or "").split(",") if s.strip()]

    if args.list_books:
        if not args.bundle:
            raise SystemExit("--list-books needs --bundle <path>")
        books = read_bundle(args.bundle)
        if not books:
            raise SystemExit(f"no collections found under {args.bundle}")
        for b in books:
            print(f"{b.slug}\t{b.title}\t{len(b.modules)} modules")
        return

    if args.outline:
        if not args.bundle:
            raise SystemExit("--outline needs --bundle <path>")
        sys.stdout.reconfigure(errors="replace")  # titles may hold characters the console cannot show
        try:
            print("\n".join(outline_lines(args.bundle, args.book, exclude)))
        except ValueError as exc:
            raise SystemExit(str(exc))
        return

    if args.fixtures:
        label = args.book or "calculus-volume-1"
        paths = ["tests/fixtures/m53472.cnxml", "tests/fixtures/m53481.cnxml"]
        chunks = [c for p in paths for c in parse_cnxml_file(p, label)]
        print(f"parsed {len(paths)} fixture modules as '{label}'")
    elif args.bundle:
        try:
            chunks, report = collect_chunks(args.bundle, args.book, exclude)
        except ValueError as exc:
            raise SystemExit(str(exc))
        if exclude:
            print(f"leaving out: {', '.join(exclude)}")
        for slug, st in report.per_book.items():
            print(f"{slug}: {st['modules']} modules, {st['chunks']} chunks")
        if report.missing:
            print(f"skipped {len(report.missing)} modules listed in a collection but missing on disk")
        for module_id, err in report.failed:
            print(f"FAILED to parse {module_id}: {err}")
    else:
        raise SystemExit("pass --fixtures or --bundle <path>")

    with get_client(args.es_url) as es:
        create_index(es, index=args.index, reset=args.reset)
        n = bulk_index(es, chunks, index=args.index)
        es.indices.refresh(index=args.index)
    print(f"indexed {n} chunks into {args.index}")


if __name__ == "__main__":
    main()