"""The spoiler, which is entirely MarkRight's idea.

No Markdown flavour spells one, and HTML has no element that means it. GitHub
and Discord's ||bars|| are literal text in all four implementations here, so
they are not a carrier. What is left is a span carrying the same data attribute
that already carries underline and highlight.

It is **carried, not hidden** — no renderer conceals a plain span. That is an
honest limit rather than a failure: before this it was dropped with a warning,
which lost the author's intent altogether.
"""

import html
import re

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
from to_markdown import MARKRIGHT_ATTRIBUTE, Options
from to_markdown import transpile as mr_to_md

TAG = re.compile(r"<[^>]+>")


def node(text: str) -> str:
    return build([(1, "node", text)])


def roundtrip(text: str) -> tuple[str, str]:
    source = node(text)
    markdown, warnings = mr_to_md(source)
    assert not warnings, warnings
    return markdown.split("\n")[0], md_to_mr(markdown)


EXACT = [
    ("alone", "A ⸌hidden⸍ here."),
    ("whole text", "⸌everything⸍"),
    ("two of them", "Two ⸌one⸍ and ⸌two⸍ spoilers."),
    ("inside bold", "A ⸢bold ⸌and hidden⸍ still bold⸣."),
    ("containing bold", "A ⸌hidden ⸢and bold⸣ still hidden⸍."),
    ("containing a chip", "A ⸌hidden ⸦code⸧ here⸍."),
    ("containing super", "A ⸌x⁽2⁾⸍ with super."),
    ("crossing bold", "A ⸌spoiler crossing ⸢bold⸍ text⸣."),
    ("beside a literal star", "A ⸌hidden⸍ and a * star."),
]

# Two spans sharing an edge have no order in MarkRight — crossing is legal, so
# order carries nothing — and the trip settles them into one. Same
# canonicalisation as test_overlaps records for identical extents.
CANONICALISED = [
    ("coincident close", "A ⸢bold ⸌and hidden⸍⸣ x.", "A ⸢bold ⸌and hidden⸣⸍ x."),
    ("coincident open", "A ⸌⸦code⸧ inside⸍ it.", "A ⸦⸌code⸧ inside⸍ it."),
]


@pytest.mark.parametrize("text", [t for _, t in EXACT], ids=[n for n, _ in EXACT])
def test_survives_the_round_trip(text):
    _, back = roundtrip(text)
    assert back == node(text)


@pytest.mark.parametrize("text,expected", [(t, e) for _, t, e in CANONICALISED],
                         ids=[n for n, _, _ in CANONICALISED])
def test_a_shared_edge_settles_into_one_order(text, expected):
    _, back = roundtrip(text)
    assert back == node(expected)
    again, _ = mr_to_md(back)
    assert md_to_mr(again) == back          # and stays there


def test_it_is_no_longer_dropped():
    """It was the last format with no carrier, warned about and lost."""
    markdown, warnings = mr_to_md(node("A ⸌hidden⸍ here."))
    assert not warnings
    assert "hidden" in markdown


def test_the_attribute_is_what_carries_it():
    markdown, _ = mr_to_md(node("A ⸌hidden⸍ here."))
    assert f'{MARKRIGHT_ATTRIBUTE}="spoiler"' in markdown


def test_the_class_is_there_for_a_site_to_style():
    """Nothing in Markdown hides it, so the only way it ever hides is a site's
    own CSS finding it."""
    markdown, _ = mr_to_md(node("A ⸌hidden⸍ here."))
    assert 'class="spoiler"' in markdown


def test_a_plain_span_means_nothing():
    """Only the declaration makes a span a spoiler; an undecorated one is
    literal text, like any other tag with no mapping."""
    assert "⸌" not in md_to_mr("A <span>plain</span> here.")


def test_a_closing_tag_is_matched_to_its_opener():
    """</span> carries no attributes, so it cannot say what it closes. The
    reader keeps what each opener declared and matches against that."""
    source = md_to_mr('A <span data-markright="spoiler">x</span> y.')
    assert "⸌x⸍" in source
    assert "span" not in source


def test_the_text_is_visible_because_no_renderer_hides_a_span():
    """The honest limit, checked against a real render rather than asserted."""
    from renderers import RENDERERS

    markdown, _ = mr_to_md(node("A ⸌hidden⸍ here."))
    rendered = RENDERERS["markdown-it-py"](markdown)
    assert "hidden" in html.unescape(TAG.sub("", rendered))


def test_it_works_in_an_html_table_cell(  ):
    """Inside an HTML block the cell carries HTML markup, and the spoiler is
    already HTML, so it needs no separate spelling there."""
    source = build([
        (1, "node", "Answers"),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Question"),
        (3, "node", "Answer"),
        (2, "node", "Who did it"),
        (3, "node", "⸌the butler⸍"),
    ])
    markdown, warnings = mr_to_md(source)
    assert not warnings
    assert f'{MARKRIGHT_ATTRIBUTE}="spoiler"' in markdown
    assert md_to_mr(markdown) == source


def test_the_dedicated_marks_switch_does_not_touch_it():
    """The switch is about underline and highlight, which have two possible
    elements. A spoiler has one."""
    plain, _ = mr_to_md(node("A ⸌hidden⸍ here."))
    switched, _ = mr_to_md(node("A ⸌hidden⸍ here."), Options(dedicated_marks=True))
    assert plain == switched
