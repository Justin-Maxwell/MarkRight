"""Cross-implementation agreement.

Whether the transpiler's output survives "different systems" is an empirical
question, so it is answered here rather than by reading the CommonMark spec.
Every Markdown implementation installed on this machine renders the same output
and the results are compared character by character: each visible character must
wear the same formatting everywhere.

Implementations span more than one lineage — markdown-it-py is a CommonMark
reference port, Python-Markdown predates CommonMark entirely — so agreement is
real evidence rather than one parser agreeing with itself.

The suite skips rather than passes when fewer than two are installed, because
one implementation agreeing with itself proves nothing.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from renderers import CONFORMANT, available, compare
from test_properties import document, marked_up
from to_markdown import JOINER
from to_markdown import transpile as mr_to_md

INSTALLED = available({"commonmark"})

pytestmark = pytest.mark.skipif(
    len(INSTALLED) < 2,
    reason=f"need two implementations to compare, found {sorted(INSTALLED)}",
)


def shapes(markdown: str) -> set[str]:
    return {shape for shape, _ in compare(markdown, {"commonmark"}).values()}


def texts(markdown: str) -> set[str]:
    return {visible for _, visible in compare(markdown, {"commonmark"}).values()}


@given(marked_up())
def test_every_implementation_agrees(case):
    """One rendering per implementation, all identical. A disagreement means the
    output relies on behaviour that is not portable, whatever the spec says."""
    markdown, _ = mr_to_md(document(case[0]))
    found = shapes(markdown)
    assert len(found) == 1, f"{markdown!r} rendered {len(found)} different ways: {found}"


@given(marked_up())
def test_no_delimiter_leaks_into_the_visible_text(case):
    """A delimiter that fails to parse shows up as a literal asterisk or
    underscore in the output. That is corruption, not a rendering preference."""
    markdown, _ = mr_to_md(document(case[0]))
    for visible in texts(markdown):
        assert "*" not in visible
        assert "__" not in visible
        assert "~~" not in visible


@given(marked_up())
def test_the_joiner_is_the_only_character_added(case):
    """The transpiler may insert a word joiner to part two delimiter runs.
    Nothing else it emits may reach the reader as content."""
    text = case[0]
    markdown, _ = mr_to_md(document(text))
    plain = "".join(ch for ch in text if ch not in "⸢⸣⹙⹚⸡⸠⸦⸧")
    for visible in texts(markdown):
        assert visible.replace(JOINER, "") == plain


CROSSINGS = {
    "tight": "⸢a⹙b⸣c⹚",
    "spaced": "⸢contained to ⹙the EU⸣ tier only⹚",
    "intraword_tight": "x⸢a⹙b⸣c⹚y",
    "coincident_start": "⸢⹙both here⸣ italic on⹚",
    "coincident_end": "⸢bold on ⹙both here⸣⹚",
    "triple": "⸢a ⹙b ⸡c⸣ d⹚ e⸠",
}


def test_emitted_tables_render_identically_everywhere():
    """A table is the one construct where the emitted delimiter is structural
    rather than inline, so an implementation that reads the pipes differently
    would produce a different document, not merely different formatting."""
    from examples import build
    from test_tables import EXACT

    for name in ("plain", "alignment", "inline_markup_in_cells"):
        markdown, _ = mr_to_md(build(EXACT[name]))
        rendered = compare(markdown, {"commonmark"})
        cells = {visible.replace(" ", "") for _, visible in rendered.values()}
        assert len(cells) == 1, f"{name}: {rendered}"


@pytest.mark.parametrize("name", sorted(CROSSINGS))
def test_named_crossings_render_identically_everywhere(name):
    markdown, _ = mr_to_md(document(CROSSINGS[name]))
    rendered = compare(markdown, {"commonmark"})
    found = {shape for shape, _ in rendered.values()}
    assert len(found) == 1, "\n".join(
        [f"{markdown!r}"] + [f"  {who:<18} {s!r} {v!r}" for who, (s, v) in rendered.items()]
    )
