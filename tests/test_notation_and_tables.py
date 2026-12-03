"""Math notation (brackets, limits and sums, accents) and tables, found by auditing the algebra bundles."""

import re

from search.parse_osbooks import parse_cnxml_string

DOC = (
    '<document xmlns="http://cnx.rice.edu/cnxml" xmlns:m="http://www.w3.org/1998/Math/MathML">'
    "<title>T</title><content>{body}</content></document>"
)


def parse(body: str):
    return parse_cnxml_string(DOC.format(body=body), "m1", "book")


def linear(fragment: str) -> str:
    """Text of one equation written as unprefixed MathML tags, e.g. '<mi>x</mi>'."""
    prefixed = re.sub(r"<(/?)([A-Za-z]+)", r"<\1m:\2", fragment)
    return parse(f"<para><m:math>{prefixed}</m:math></para>")[0].text


# ---------- brackets ----------

def test_mfenced_keeps_default_parentheses_and_commas():
    assert linear("<mfenced><mi>a</mi><mi>b</mi></mfenced>") == "(a,b)"


def test_mfenced_intervals_and_absolute_value():
    assert linear('<mfenced open="[" close=")"><mn>0</mn><mn>5</mn></mfenced>') == "[0,5)"
    assert linear('<mfenced open="|" close="|"><mi>x</mi></mfenced>') == "|x|"
    assert linear('<mfenced separators=""><mi>a</mi><mi>b</mi></mfenced>') == "(ab)"
    assert linear('<mfenced separators=";"><mi>a</mi><mi>b</mi><mi>c</mi></mfenced>') == "(a;b;c)"


def test_mfenced_as_a_base_is_not_double_wrapped():
    text = linear("<msup><mfenced><mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow></mfenced><mn>2</mn></msup>")
    assert text == "(x+1)^2"


# ---------- limits, sums, accents ----------

def test_limit_and_sum_keep_their_bounds():
    assert linear("<munder><mo>lim</mo><mrow><mi>x</mi><mo>\u2192</mo><mn>0</mn></mrow></munder>") == "lim_(x\u21920)"
    total = linear(
        "<munderover><mo>\u2211</mo><mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mi>n</mi></munderover>"
    )
    assert total == "\u2211_(i=1)^n"


def test_the_summand_is_not_glued_to_a_simple_upper_bound():
    bounds = "<mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mn>5</mn>"
    summand = "<msup><mn>3</mn><mi>i</mi></msup>"
    assert linear(f"<mrow><munderover><mo>\u2211</mo>{bounds}</munderover>{summand}</mrow>") == "\u2211_(i=1)^5 3^i"
    long_bound = "<mrow><mi>n</mi><mo>+</mo><mn>1</mn></mrow>"
    text = linear(f"<mrow><munderover><mo>\u2211</mo><mi>i</mi>{long_bound}</munderover>{summand}</mrow>")
    assert text == "\u2211_i^(n+1)3^i"


def test_accents_are_written_as_words():
    assert linear("<mover><mi>x</mi><mo>\u00af</mo></mover>") == "bar(x)"
    assert linear("<mover><mi>p</mi><mo>^</mo></mover>") == "hat(p)"
    assert linear("<mover><mi>v</mi><mo>\u2192</mo></mover>") == "vec(v)"
    assert linear("<munder><mi>x</mi><mo>\u00af</mo></munder>") == "underline(x)"
    assert linear("<mover><mi>x</mi><mn>2</mn></mover>") == "x^2", "a non-accent over-script is a superscript"


def test_prescripts_for_combinations():
    nCr = "<mmultiscripts><mi>C</mi><mi>r</mi><none/><mprescripts/><mi>n</mi><none/></mmultiscripts>"
    assert linear(nCr) == "_nC_r"


def test_cancel_radical_and_phantom():
    assert linear('<menclose notation="updiagonalstrike"><mi>x</mi></menclose>') == "cancel(x)"
    assert linear('<menclose notation="radical"><mn>5</mn></menclose>') == "sqrt(5)"
    assert linear('<menclose notation="box"><mi>y</mi></menclose>') == "y"
    assert linear("<mrow><mi>a</mi><mphantom><mn>999</mn></mphantom><mi>b</mi></mrow>") == "ab"


# ---------- inline superscripts, subscripts, footnotes ----------

def test_inline_sup_sub_become_exponent_and_subscript():
    text = parse("<para>Volume is 5 ft<sup>3</sup>, H<sub>0</sub> holds, 10<sup>-3</sup>, x<sub>total sample</sub>.</para>")[0].text
    assert "5 ft^3," in text and "H_0 holds" in text
    assert "10^(-3)," in text and "x_(total sample)." in text


def test_footnote_is_marked_instead_of_running_into_the_sentence():
    text = parse("<para>Fees apply<footnote>Taxes extra.</footnote> to all.</para>")[0].text
    assert text == "Fees apply[Footnote: Taxes extra.] to all."


# ---------- tables ----------

def table(rows, title=None, extra=""):
    head = f"<title>{title}</title>" if title else ""
    body = "".join("<row>" + "".join(f"<entry>{c}</entry>" for c in r) + "</row>" for r in rows)
    return f'<table id="t">{head}<tgroup cols="{len(rows[0])}"><tbody>{body}</tbody></tgroup>{extra}</table>'


def test_table_becomes_one_readable_block():
    chunks = parse(table([["x", "y"], ["1", "1"], ["2", "4"]], title="Squares"))
    assert chunks[0].text == "[Table] Squares. x | y ; 1 | 1 ; 2 | 4"


def test_table_cells_use_the_math_converter_and_record_equations():
    cell = '<m:math><m:msup><m:mi>x</m:mi><m:mn>2</m:mn></m:msup></m:math>'
    chunk = parse(table([["x", "f"], ["3", cell]]))[0]
    assert "3 | x^2" in chunk.text and "x^2" in chunk.equations


def test_long_table_is_cut_with_a_count_of_the_rows_left_out():
    rows = [[f"row{i}", "a longer cell of text to take up room"] for i in range(200)]
    chunks = parse(table(rows))
    assert len(chunks) == 1 and len(chunks[0].text) <= 1500
    assert re.search(r"\[\+\d+ more rows\]$", chunks[0].text) and "row0 |" in chunks[0].text


def test_empty_and_image_only_tables_are_skipped():
    assert parse(table([["", ""], ["", ""]])) == []
    assert parse('<table id="t"><tgroup cols="1"><tbody><row><entry><media alt="graph"><image src="a.png"/></media></entry></row></tbody></tgroup></table>') == []


def test_tables_inside_examples_and_list_items_keep_their_structure():
    example = (
        "<example><exercise><problem><para>Fill in the table.</para>"
        + table([["n", "n^2"], ["2", "4"]])
        + "</problem></exercise></example>"
    )
    assert "Problem: Fill in the table. [Table] n | n^2 ; 2 | 4" in parse(example)[0].text
    item = "<list><item>" + table([["a", "b"]]) + "</item></list>"
    assert "- [Table] a | b" in parse(item)[0].text


def test_nested_table_rows_are_not_duplicated():
    inner = table([["inner"]])
    outer = f'<table id="o"><tgroup cols="1"><tbody><row><entry>outer {inner}</entry></row></tbody></tgroup></table>'
    text = parse(outer)[0].text
    assert text.count("inner") == 1


def test_single_words_written_as_text_are_not_parenthesised():
    """OpenStax writes log, x and m as <mtext> as often as <mi>: log_b(x), not (log)_b(x)."""
    assert linear("<msub><mtext>log</mtext><mi>b</mi></msub><mo>(</mo><mi>x</mi><mo>)</mo>") == "log_b(x)"
    assert linear("<msup><mtext>x</mtext><mn>2</mn></msup>") == "x^2"
    assert linear("<msup><mn>2</mn><mtext>x</mtext></msup>") == "2^x"
    assert linear("<msup><mi>x</mi><mtext>two words</mtext></msup>") == "x^(two words)"