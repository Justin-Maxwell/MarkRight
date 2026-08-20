"""The line-prefix separators.

Exactly one inline whitespace character in each position, and mandatory —
a marker jammed against the rail is malformed, not terse. Nominally EM after
the rail and EN after the marker.

Read lenient, write canonical: any Space_Separator parses, because a console
collapses EM and EN to one width and source authored there arrives with plain
spaces. Tab parses too and is normalised away, since dropping the line it turns
up on would lose content over a keystroke.

Never a run. Consuming one would swallow leading whitespace in the node's own
text, which is significant — a line of a fenced code block carries its
indentation.
"""

import unicodedata

import pytest

from lint import lint
from markright import (
    CANONICAL_SEPARATORS,
    CR,
    EM,
    EN,
    MARK_BLANK,
    MARK_NODE,
    RAIL_CONTENT,
    SEPARATORS,
    SOH,
    US,
    emit,
    parse,
)

HEADER = SOH + "MarkRight" + US + "0.2" + US + "boxdraw" + US + CR
CANONICAL = RAIL_CONTENT + EM + MARK_NODE + EN + "text"
TAB = "\t"


def document(body: str) -> str:
    return HEADER + "\n" + body


def read(body: str):
    doc = parse(document(body))
    return doc, doc.warnings


def codes(body: str) -> list[str]:
    return [f.code for f in lint(document(body))]


# --- the accepted set --------------------------------------------------------


def test_the_canonical_set_is_exactly_space_separator():
    """One rule rather than a hand-picked handful: every character whose
    Unicode category is Zs, and no other."""
    category = {chr(c) for c in range(0x110000)
                if unicodedata.category(chr(c)) == "Zs"}
    assert CANONICAL_SEPARATORS == category


def test_em_and_en_are_in_it():
    assert {EM, EN} <= CANONICAL_SEPARATORS


def test_tab_is_read_but_is_not_canonical():
    assert TAB in SEPARATORS
    assert TAB not in CANONICAL_SEPARATORS


def test_a_line_break_is_not_a_separator():
    assert not {"\n", "\r", "\v", "\f"} & SEPARATORS


@pytest.mark.parametrize("separator", sorted(CANONICAL_SEPARATORS))
def test_every_space_separator_parses(separator):
    doc, warnings = read(RAIL_CONTENT + separator + MARK_NODE + separator + "text")
    assert not warnings
    assert doc.roots[0].text == "text"


# --- mandatory ---------------------------------------------------------------


def test_missing_after_the_rail_is_said():
    _, warnings = read(RAIL_CONTENT + MARK_NODE + EN + "text")
    assert any("rail and the marker" in w for w in warnings)
    assert "MR025" in codes(RAIL_CONTENT + MARK_NODE + EN + "text")


def test_missing_after_the_marker_is_said():
    _, warnings = read(RAIL_CONTENT + EM + MARK_NODE + "text")
    assert any("marker and the text" in w for w in warnings)
    assert "MR025" in codes(RAIL_CONTENT + EM + MARK_NODE + "text")


def test_the_line_still_parses_either_way():
    """There is no such thing as a malformed line. The absence is reported,
    not punished."""
    doc, _ = read(RAIL_CONTENT + MARK_NODE + "text")
    assert doc.roots[0].text == "text"
    assert doc.roots[0].kind == "node"


def test_a_blank_node_needs_no_separator_after_its_marker():
    """┅ ends the line, so there is nothing there to separate it from."""
    doc, warnings = read(RAIL_CONTENT + EM + MARK_BLANK)
    assert not warnings
    assert not codes(RAIL_CONTENT + EM + MARK_BLANK)
    assert doc.roots[0].blank


def test_a_line_that_is_not_markright_reports_only_that():
    """A missing separator is said once a marker is confirmed, or every line of
    a Markdown file would report one too."""
    _, warnings = read("just some prose")
    assert len(warnings) == 1
    assert "no rail glyph" in warnings[0]


# --- canonical on the way out ------------------------------------------------


@pytest.mark.parametrize("separator", [" ", TAB, " ", " "])
def test_anything_accepted_is_written_back_as_em_and_en(separator):
    doc, _ = read(RAIL_CONTENT + separator + MARK_NODE + separator + "text")
    assert emit(doc).split("\n")[1] == CANONICAL


def test_the_canonical_form_is_quiet():
    assert not read(CANONICAL)[1]
    assert not codes(CANONICAL)


@pytest.mark.parametrize("separator", [" ", TAB, " "])
def test_a_non_canonical_separator_is_reported_as_info(separator):
    found = [f for f in lint(document(
        RAIL_CONTENT + separator + MARK_NODE + EN + "text")) if f.code == "MR006"]
    assert len(found) == 1
    assert found[0].severity == "info"


# --- exactly one -------------------------------------------------------------


def test_only_one_separator_is_consumed():
    """The rest is the node's own text, and in a code block that indentation
    is content."""
    doc, _ = read(RAIL_CONTENT + EM + MARK_NODE + EN + "    indented")
    assert doc.roots[0].text == "    indented"


def test_a_second_separator_survives_as_text():
    doc, _ = read(RAIL_CONTENT + EM + MARK_NODE + EN + EN + "text")
    assert doc.roots[0].text == EN + "text"
