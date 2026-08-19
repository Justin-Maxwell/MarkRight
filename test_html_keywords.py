"""The keywords Markdown spells with HTML.

No Markdown flavour has a syntax for superscript, subscript, a disclosure
widget, centring, an opaque class, or a definition list. Every implementation
that supports them uses HTML — so HTML is what Markdown means by them.

MarkRight's rule against HTML is about MarkRight's own syntax. What the Markdown
side carries is Markdown's business, and this is what Markdown does.

The two obvious alternative spellings were measured and both fail. `x^2^` is
literal in every implementation. `H~2~O` is worse than literal: the GFM spec
permits a single tilde for strikethrough, and marko implements that, so the
same source is subscript in one reader and struck text in another. markdown-it
and mistune require two tildes — which makes the spelling unsafe rather than
merely unsupported, since it means different things in different places.
"""

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
from renderers import compare
from to_markdown import Options
from to_markdown import transpile as mr_to_md

EXACT = {
    "superscript": [(1, "node", "x⁽2⁾ is squared")],
    "subscript": [(1, "node", "H₍2₎O is water")],
    "both": [(1, "node", "x⁽2⁾ and H₍2₎O")],
    "superscript_in_emphasis": [(1, "node", "⸢x⁽2⁾ y⸣ bold")],
    "collapsed": [
        (1, "node", "Show the detail"),
        (2, "metanode", "⸋ $collapsed"),
        (2, "node", "Hidden until opened."),
    ],
    "collapsible": [
        (1, "node", "Always open"),
        (2, "metanode", "⸋ $collapsible"),
        (2, "node", "Visible by default."),
    ],
    "collapsed_with_several_children": [
        (1, "node", "Detail"),
        (2, "metanode", "⸋ $collapsed"),
        (2, "node", "First block."),
        (2, "node", "Second block."),
    ],
    "centered": [
        (1, "node", "Centred heading"),
        (2, "metanode", "⸋ $centered"),
        (2, "node", "And its child."),
    ],
    "styleclass": [
        (1, "node", "Styled block"),
        (2, "metanode", "⸋ $styleclass=callout"),
        (2, "node", "Inside it."),
    ],
    "definition": [
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $definition"),
        (2, "node", "A small gadget."),
    ],
}


@pytest.mark.parametrize("name", sorted(EXACT))
def test_roundtrips(name):
    source = build(EXACT[name])
    markdown, warnings = mr_to_md(source)
    assert not warnings
    assert md_to_mr(markdown) == source


def test_superscript_emits_html_not_a_caret():
    """`x^2^` renders literally in every implementation measured, so the caret
    spelling would produce visible carets rather than a superscript."""
    markdown, _ = mr_to_md(build([(1, "node", "x⁽2⁾")]))
    assert "<sup>2</sup>" in markdown
    assert "^" not in markdown


def test_subscript_avoids_the_tilde_spelling():
    """The GFM spec permits a single tilde for strikethrough, so `H~2~O` means
    different things in different readers."""
    markdown, _ = mr_to_md(build([(1, "node", "H₍2₎O")]))
    assert "<sub>2</sub>" in markdown
    assert "~" not in markdown


def test_the_tilde_spelling_is_read_inconsistently():
    """The measurement the choice above rests on, kept as a test so it cannot
    quietly stop being true.

    Not every implementation takes a single tilde as strikethrough — markdown-it
    and mistune want two. But one taking it is enough: the same bytes then mean
    subscript in one reader and struck text in another.
    """
    rendered = compare("H~2~O", {"strike"})
    assert rendered, "no implementation with strikethrough installed"
    readings = {visible for _, visible in rendered.values()}
    assert len(readings) > 1, f"expected disagreement, got {readings}"


def test_details_has_a_blank_line_after_the_summary():
    """The documented cause of a details block failing to render."""
    markdown, _ = mr_to_md(build(EXACT["collapsed"]))
    assert "</summary>\n\n" in markdown


def test_collapsible_is_the_open_form():
    open_md, _ = mr_to_md(build(EXACT["collapsible"]))
    shut_md, _ = mr_to_md(build(EXACT["collapsed"]))
    assert "<details open>" in open_md
    assert "<details>" in shut_md


def test_no_html_reaches_the_markright_side():
    """The rule that matters: whatever the Markdown carries, MarkRight holds
    none of it."""
    for lines in EXACT.values():
        source = build(lines)
        markdown, _ = mr_to_md(source)
        back = md_to_mr(markdown)
        for tag in ("<sup", "<sub", "<details", "<div", "<dl", "<dt", "<dd", "<summary"):
            assert tag not in back, f"{tag} leaked into MarkRight"


# --- the dedicated-marks switch ---------------------------------------------

MARKS = [
    (1, "node", "⹛under⹜ and ⸤high⸥ in prose"),
    (1, "node", "In a table"),
    (2, "node", "Kind"),
    (3, "metanode", "⸋ $table"),
    (2, "node", "⹛under⹜ ⸤high⸥"),
]

DEDICATED = Options(dedicated_marks=True)


def test_switch_off_keeps_markdown_free_of_marks():
    """The default. Underline and highlight ride the underscore spellings, so
    plain Markdown carries no HTML for them at all."""
    markdown, _ = mr_to_md(build(MARKS))
    assert "_under_ and __high__" in markdown
    assert "<u>" not in markdown
    assert "<mark>" not in markdown


def test_switch_off_uses_presentational_tags_where_html_is_forced():
    """A table cell has to be HTML, and there the text is drawn as italic or
    bold without meaning emphasis — so <i> and <b>, not <em> and <strong>."""
    markdown, _ = mr_to_md(build(MARKS))
    assert '<i data-markright="underline">under</i>' in markdown
    assert '<b data-markright="highlight">high</b>' in markdown
    assert "<em>" not in markdown and "<strong>" not in markdown


def test_switch_on_uses_the_dedicated_elements_everywhere():
    markdown, _ = mr_to_md(build(MARKS), DEDICATED)
    assert "<u>under</u> and <mark>high</mark>" in markdown
    assert "_under_" not in markdown
    assert "data-markright" not in markdown


@pytest.mark.parametrize("options", [Options(), DEDICATED], ids=["off", "on"])
def test_both_switch_positions_roundtrip(options):
    source = build(MARKS)
    markdown, warnings = mr_to_md(source, options)
    assert not warnings
    assert md_to_mr(markdown) == source


def test_the_data_attribute_is_the_conforming_spelling():
    """A bare markright="…" attribute parses identically in every implementation
    but is non-conforming HTML. data-* is the spec's own mechanism for author
    data, so that is what is emitted."""
    markdown, _ = mr_to_md(build(MARKS))
    assert 'data-markright="' in markdown
    assert ' markright="' not in markdown


def test_a_plain_bold_or_italic_tag_is_not_a_mark():
    """Without the attribute, <i> and <b> mean what they say."""
    once = md_to_mr("<i>just italic</i> and <b>just bold</b>\n")
    assert "⹙just italic⹚" in once
    assert "⸢just bold⸣" in once
