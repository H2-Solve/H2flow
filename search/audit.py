"""Audit a bundle before loading it: what will the parser handle, skip or misread?

  python -m search.audit --bundle C:\\path\\to\\osbooks-college-algebra-bundle
  python -m search.audit --bundle ... --book precalculus-2e --top 25
  python -m search.audit --bundle ... --samples 2     # show real examples of each problem

Reports load health (modules, failures, chunks), content skipped on purpose (media), table sizes, and
elements the parser does not recognise, in the book XML and in the math. Nothing is written to
Elasticsearch. Keep KNOWN_CNXML / KNOWN_MATHML in step with parse_osbooks.py.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

from .bundle import _select_books
from .parse_osbooks import CNXML_NS, MATH_NS, parse_cnxml_string

# Book-XML elements the parser handles, or whose text it reads correctly as plain text.
# Keep this in step with parse_osbooks.py: anything missing here is reported as unrecognised.
KNOWN_CNXML = {
    "document", "title", "content", "section", "para", "equation", "figure", "caption", "list", "item",
    "example", "exercise", "problem", "solution", "note", "definition", "rule", "term", "meaning",
    "glossary", "commentary", "statement", "proof", "label", "emphasis", "link", "newline", "space",
    "cite", "quote", "code", "foreign", "span", "name", "media", "image", "table", "colspec",
    "cite-title", "div",  # their text is read correctly as plain text
    "sup", "sub", "footnote",  # written as ^x, _x and [Footnote: ...]
    "tgroup", "thead", "tbody", "tfoot", "row", "entry",  # table structure (tables become "a | b ; c | d")
}
# Math elements the converter handles; anything else is just concatenated.
KNOWN_MATHML = {
    "math", "mrow", "mi", "mn", "mo", "mtext", "mspace", "msup", "msub", "msubsup",
    "mfrac", "msqrt", "mroot", "mtr", "mtd", "mtable",
    "mfenced", "munder", "mover", "munderover", "mmultiscripts", "mprescripts", "none",
    "menclose", "mphantom", "mstyle", "mpadded",
}
SUBTREES_NOT_READ = ("media",)  # the parser skips everything inside these


def _split(tag: str) -> tuple[str, str]:
    if tag.startswith("{"):
        ns, _, name = tag[1:].partition("}")
        return ns, name
    return "", tag


def _clean(xml: str) -> str:
    """Readable XML: no namespace declarations or prefixes, one line."""
    xml = re.sub(r'\s+xmlns(?::\w+)?="[^"]*"', "", xml)
    xml = re.sub(r"(</?)\w+:", r"\1", xml)
    return " ".join(xml.split())


def _context(parent: ET.Element, child: ET.Element) -> str:
    """The XML around child, e.g. '...5 ft<sup>3</sup> today...'."""
    name = _split(child.tag)[1]
    text = _clean(ET.tostring(parent, encoding="unicode"))
    i = text.find("<" + name)
    if i < 0:
        return text[:240]
    return ("..." if i > 100 else "") + text[max(0, i - 100): i + 140] + "..."


def table_rows(table: ET.Element) -> list[list[str]]:
    """Cell text for each row of a table, e.g. [['x', 'y'], ['1', '2']]."""
    rows = []
    for el in table.iter():
        if _split(el.tag)[1] == "row":
            rows.append([" ".join("".join(c.itertext()).split()) for c in el if _split(c.tag)[1] == "entry"])
    return rows


def inventory(root: ET.Element, samples: int = 0):
    """Element-name counts under <content> and <glossary>.

    Returns (book XML counts, MathML counts, tables as [rows, cols, chars], snippets) where snippets
    are (name, text) examples of unrecognised elements and of tables, at most `samples` per name.
    """
    cnxml: Counter = Counter()
    math: Counter = Counter()
    tables: list[list[int]] = []
    snippets: list[tuple[str, str]] = []
    taken: Counter = Counter()

    def sample(name: str, text: str) -> None:
        if samples and taken[name] < samples:
            taken[name] += 1
            snippets.append((name, text))

    def walk(el: ET.Element) -> None:
        for child in el:
            ns, name = _split(child.tag)
            if ns == MATH_NS:
                math[name] += 1
                if name not in KNOWN_MATHML:
                    sample(name, _context(el, child))
                walk(child)
            elif ns == CNXML_NS:
                cnxml[name] += 1
                if name == "table":
                    rows = table_rows(child)
                    cols = max((len(r) for r in rows), default=0)
                    tables.append([len(rows), cols, sum(len(c) for r in rows for c in r)])
                    kind = "table (grid)" if len(rows) > 1 and cols > 1 else "table (single row/column)"
                    preview = " ; ".join(" | ".join(r) for r in rows[:5])
                    sample(kind, f"{len(rows)} rows x {cols} cols: {preview[:240]}")
                elif name not in KNOWN_CNXML:
                    sample(name, _context(el, child))
                if name not in SUBTREES_NOT_READ:
                    walk(child)

    for part in ("content", "glossary"):
        el = root.find(f"{{{CNXML_NS}}}{part}")
        if el is not None:
            walk(el)
    return cnxml, math, tables, snippets


def audit_bundle(bundle_root: str, book_slug: str | None = None, samples: int = 0) -> dict:
    books = _select_books(bundle_root, book_slug)
    report: dict = {
        "root": bundle_root, "books": [], "missing": [], "failed": [], "zero_chunk": [],
        "modules": 0, "chunk_lengths": [], "cnxml": Counter(), "math": Counter(),
        "where": {"cnxml": defaultdict(list), "math": defaultdict(list)},
        "modules_with": defaultdict(set), "tables": [], "samples": defaultdict(list), "titles": {},
    }
    seen: set[str] = set()
    for book in books:
        listed = [m for m, _ in book.modules]
        shared = sum(1 for m in set(listed) if m in seen)
        report["books"].append({"slug": book.slug, "title": book.title, "listed": len(set(listed)), "shared": shared})
        for module_id in listed:
            if module_id in seen:
                continue
            seen.add(module_id)
            path = os.path.join(bundle_root, "modules", module_id, "index.cnxml")
            if not os.path.isfile(path):
                report["missing"].append(module_id)
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    xml_str = f.read()
                root = ET.fromstring(xml_str)
                cnxml, math, tables, snippets = inventory(root, samples)
                chunks = parse_cnxml_string(xml_str, module_id, book.slug)
            except Exception as exc:  # report it and keep auditing
                report["failed"].append((module_id, repr(exc)[:140]))
                continue
            report["modules"] += 1
            if not chunks:
                report["zero_chunk"].append(module_id)
                title_el = root.find(f"{{{CNXML_NS}}}title")
                report["titles"][module_id] = " ".join("".join(title_el.itertext()).split()) if title_el is not None else ""
            report["chunk_lengths"].extend(len(c.text) for c in chunks)
            report["tables"].extend(tables)
            for name, text in snippets:
                if len(report["samples"][name]) < samples:
                    report["samples"][name].append((module_id, text))
            for kind, counts in (("cnxml", cnxml), ("math", math)):
                report[kind].update(counts)
                for name in counts:
                    report["where"][kind][name].append(module_id)
            for name in ("media", "table"):
                if cnxml.get(name):
                    report["modules_with"][name].add(module_id)
    return report


def format_report(report: dict, top: int = 15) -> list[str]:
    lens = report["chunk_lengths"]
    lines = [f"AUDIT  {report['root']}", "", "Books"]
    for b in report["books"]:
        lines.append(f"  {b['slug']:<42} {b['listed']:>4} modules ({b['shared']} also in earlier books)")
    lines += [
        "",
        f"Modules parsed: {report['modules']}   missing on disk: {len(report['missing'])}   "
        f"failed: {len(report['failed'])}   produced no chunks: {len(report['zero_chunk'])}",
        f"Chunks: {len(lens)}" + (f"   average {sum(lens) // len(lens)} chars, longest {max(lens)}" if lens else ""),
    ]
    for module_id, err in report["failed"][:5]:
        lines.append(f"  FAILED {module_id}: {err}")
    if report["zero_chunk"]:
        lines.append("  no chunks: " + ", ".join(
            f"{m} ({report['titles'].get(m) or 'untitled'})" for m in report["zero_chunk"][:10]))
    lines += ["", "Skipped on purpose (their text is not indexed)"]
    for name in SUBTREES_NOT_READ:
        lines.append(f"  {name}: {report['cnxml'].get(name, 0)} in {len(report['modules_with'][name])} modules")
    lines += ["", "Tables (indexed as text: 'a | b ; c | d')"]
    lines.append(f"  table: {report['cnxml'].get('table', 0)} in {len(report['modules_with']['table'])} modules")
    tables = report["tables"]
    if tables:
        chars = sum(t[2] for t in tables)
        tiny = sum(1 for t in tables if t[0] <= 1 or t[1] <= 1)
        big = sum(1 for t in tables if t[0] >= 10)
        lines.append(f"    table text: {chars:,} characters (average {chars // len(tables)} per table); "
                     f"{tiny} have a single row or column; {big} have 10+ rows (cut at 1,500 characters)")
    for kind, label, known in (("cnxml", "book XML", KNOWN_CNXML), ("math", "math (MathML)", KNOWN_MATHML)):
        unknown = [(n, c) for n, c in report[kind].most_common() if n not in known]
        lines += ["", f"Unrecognised {label} elements (read as plain text; may lose meaning)"]
        if not unknown:
            lines.append("  none")
        for name, count in unknown[:top]:
            mods = list(dict.fromkeys(report["where"][kind][name]))
            lines.append(f"  {name:<16} {count:>6}  in {len(mods):>3} modules  e.g. {', '.join(mods[:3])}")
    if report["samples"]:
        lines += ["", "Examples (XML around the element, or a table's first rows; module id first)"]
        for name, items in report["samples"].items():
            for module_id, text in items:
                lines.append(f"  {name} [{module_id}]  {text}")
    return lines


def main() -> None:
    sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--book", default=None, help="audit one book of the bundle (default: all)")
    ap.add_argument("--top", type=int, default=15, help="how many unrecognised elements to list")
    ap.add_argument("--samples", type=int, default=0, help="show this many real examples of each problem")
    args = ap.parse_args()
    try:
        report = audit_bundle(args.bundle, args.book, args.samples)
    except ValueError as exc:
        raise SystemExit(str(exc))
    print("\n".join(format_report(report, args.top)))


if __name__ == "__main__":
    main()