"""Round-trip tests for span overlap, which is where MarkRight and Markdown
disagree most.

MarkRight treats crossing and overlapping spans as valid data. Markdown has no
representation for them, so the writer resolves a crossing by closing and
reopening, and the reader recovers it from per-character formatting rather than
from delimiter nesting. These tests pin down where that survives and where it
does not.

Anything marked xfail is a known defect, not a skipped idea. strict=True means
a fix turns the test red, so nothing here can be quietly resolved.
"""

import pytest

from from_markdown import transpile as md_to_mr
from markright import CR, EM, EN, MARK_NODE, RAIL_CONTENT, SOH, US, VERSION
from to_markdown import transpile as mr_to_md

HEADER = SOH + "MarkRight" + US + VERSION + US + "boxdraw" + US + CR


def document(text: str) -> str:
    """One depth-1 content node carrying text."""
    return HEADER + "\n" + RAIL_CONTENT + EM + MARK_NODE + EN + text


def roundtrip(text: str) -> tuple[str, str]:
    source = document(text)
    markdown, _ = mr_to_md(source)
    return markdown, md_to_mr(markdown)


# Bold ⸢⸣, italic ⹙⹚, strike ⸡⸠, chip ⸦⸧, underline ⹛⹜, highlight ⸤⸥
EXACT = [
    ("plain", "no markup at all"),
    ("whole_text", "⸢everything⸣"),
    ("at_start", "⸢head⸣ and tail"),
    ("at_end", "head and ⸢tail⸣"),
    ("disjoint", "⸢one⸣ then ⹙two⹚"),
    ("nested", "⸢outer ⹙inner⹚ rest⸣"),
    ("nested_three_deep", "⸢a ⹙b ⸡c⸠ d⹚ e⸣"),
    ("adjacent_same_kind", "⹙one⹚ ⹙two⹚"),
    ("adjacent_near_other_boundary", "⸢x⸣ ⹙one⹚ ⹙two⹚"),
    ("crossing_spaced", "⸢contained to ⹙the EU⸣ tier only⹚"),
    ("crossing_spaced_strike", "⸡struck and ⹙slanted⸠ still slanted⹚"),
    ("coincident_start_crossing", "⸢⹙both here⸣ italic on⹚"),
    ("coincident_end_crossing", "⸢bold on ⹙both here⸣⹚"),
    ("triple_crossing", "⸢a ⹙b ⸡c⸣ d⹚ e⸠"),
    ("two_crossings_apart", "⸢a ⹙b⸣ c⹚ and ⸡d ⸦e⸠ f⸧"),
    ("crossing_into_chip", "⸢a ⸦b⸣ c⸧"),
    # Fixed by giving bold and italic different delimiters, so their runs can
    # no longer merge. Was xfail until 2026-08-19.
    ("crossing_tight", "⸢a⹙b⸣c⹚"),
    ("crossing_tight_multiword", "⸢contained to⹙the EU⸣tier only⹚"),
    ("crossing_tight_intraword", "x⸢a⹙b⸣c⹚y"),
    # Markdown's spare spelling for emphasis and strong carries these, so they
    # survive rather than collapsing. Was lossy until 2026-08-19.
    ("underline_survives", "⹛underlined⹜"),
    ("highlight_survives", "⸤highlighted⸥"),
    ("all_four_emphases", "⸢bold⸣ ⹙italic⹚ ⹛under⹜ ⸤high⸥"),
]

# Reordered but equivalent. Two spans of identical extent have no nesting order
# in MarkRight — crossing is legal, so order carries nothing — and the round
# trip settles them into one canonical order.
CANONICALISED = [
    ("identical_extent", "⸢⹙same span⹚⸣", "⸢⹙same span⸣⹚"),
]

# Documented-lossy: the mapping is deliberate, so the test asserts what it
# becomes rather than pretending it survives.
# The underscore forms will not emphasise inside a word, so a span with an
# alphanumeric against either edge falls back to the asterisk spelling — and
# loses the distinction when it does. That is the only case where it is lost.
COLLAPSING = [
    ("underline_intraword_becomes_italic", "x⹛a⹜y", "x⹙a⹚y"),
    ("highlight_intraword_becomes_bold", "x⸤a⸥y", "x⸢a⸣y"),
]

BROKEN = []

# These two are not broken so much as switch-dependent. With dedicated marks off,
# highlight shares ** with bold and underline shares * with italic, so a crossing
# between them is one format crossing itself, which is not a thing. Turning the
# switch on gives each its own element and the crossings survive.
SWITCH_DEPENDENT = [
    ("highlight_crossing_bold", "⸤a ⸢b⸥ c⸣"),
    ("underline_crossing_italic", "⹛a ⹙b⹜ c⹚"),
]


@pytest.mark.parametrize("text", [t for _, t in EXACT], ids=[n for n, _ in EXACT])
def test_survives_roundtrip(text):
    _, back = roundtrip(text)
    assert back == document(text)


@pytest.mark.parametrize(
    "text,expected",
    [(t, e) for _, t, e in CANONICALISED],
    ids=[n for n, _, _ in CANONICALISED],
)
def test_canonicalises(text, expected):
    _, back = roundtrip(text)
    assert back == document(expected)


@pytest.mark.parametrize(
    "text,expected",
    [(t, e) for _, t, e in COLLAPSING],
    ids=[n for n, _, _ in COLLAPSING],
)
def test_collapses_as_documented(text, expected):
    _, back = roundtrip(text)
    assert back == document(expected)


@pytest.mark.parametrize("text", [t for _, t in SWITCH_DEPENDENT],
                         ids=[n for n, _ in SWITCH_DEPENDENT])
def test_marks_crossing_their_emphasis_twin_need_the_switch(text):
    """Off, the two share a delimiter and the crossing cannot be written. On,
    each has its own element and it round-trips."""
    from to_markdown import Options

    source = document(text)
    off, _ = mr_to_md(source)
    assert md_to_mr(off) != source

    on, _ = mr_to_md(source, Options(dedicated_marks=True))
    assert md_to_mr(on) == source


def test_unpaired_bracket_is_literal():
    """Error tolerance: an unpaired bracket is data, not a parse failure."""
    markdown, _ = mr_to_md(document("a ⸢ b"))
    assert "⸢" in markdown


def test_empty_span_is_dropped():
    """A zero-length span carries nothing, and emitting it would leave an open
    delimiter that the reader takes as formatting the rest of the line."""
    _, back = roundtrip("a⸢⸣b")
    assert back == document("ab")
