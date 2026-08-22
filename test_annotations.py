"""Descriptions and comments — metadata about a node rather than content.

A description is prose about a node, inspired by Tana's, and carries its own
leading character — ⸆ U+2E06 RAISED INTERPOLATION MARKER — rather than riding
the internal-attribute form. Every other internal attribute is a *directive*
that changes how a node renders; a description is *content* that gets rendered,
and the taxonomy's own rule is that one leading glyph classifies a line with no
vocabulary lookup.

The spec's distinguishing property is that unlike a comment it *can be
displayed*, so it renders as a paragraph carrying a marker that makes it
recoverable. It takes no markup, which is a simplification rather than a cost:
nothing is parsed and anything tag-shaped is escaped.

A comment is never meant to be seen, and an HTML comment is exactly that — its
invisibility is the point rather than a shortcoming. That is measured: a comment
survives as source in three of four implementations and contributes nothing to
the visible text in any.

The switch sends descriptions to comments too, for a reader who wants them
carried but never shown. A suppressed description keeps a marker so an ordinary
comment stays distinguishable from one.
"""

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
from to_markdown import Options
from to_markdown import transpile as mr_to_md

SUPPRESSED = Options(descriptions_as_comments=True)

CASES = {
    "description": [
        (1, "node", "Reference"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Widget"),
        (3, "metanode", "⸆ A small gadget of unspecified purpose"),
    ],
    "comment": [
        (1, "node", "Reference"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Widget"),
        (3, "metanode", "⸲ a note to self, never shown"),
    ],
    "both_on_one_node": [
        (1, "node", "Reference"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Widget"),
        (3, "metanode", "⸆ A small gadget"),
        (3, "metanode", "⸲ and a note about it"),
    ],
    "on_several_siblings": [
        (1, "node", "Reference"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Widget"),
        (3, "metanode", "⸆ A small gadget"),
        (2, "node", "Sprocket"),
        (3, "metanode", "⸆ Turns things"),
    ],
    "description_with_punctuation": [
        (1, "node", "Reference"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Widget"),
        (3, "metanode", "⸆ Costs 3 < 5, and a = b; see also."),
    ],
}


def visible_text(element):
    """The text a reader would see, walking the parse tree.

    ElementTree hands comments back as elements whose tag is a function rather
    than a string, and ``itertext`` yields their contents like any other text —
    so a comment would count as visible unless they are skipped explicitly. The
    tail belongs to the parent either way, so it always counts.
    """
    for node in element.iter():
        if isinstance(node.tag, str) and node.text:
            yield node.text
        if node is not element and node.tail:
            yield node.tail


@pytest.mark.parametrize("options", [Options(), SUPPRESSED], ids=["shown", "suppressed"])
@pytest.mark.parametrize("name", sorted(CASES))
def test_roundtrips(name, options):
    source = build(CASES[name])
    markdown, warnings = mr_to_md(source, options)
    assert not warnings
    assert md_to_mr(markdown) == source


def test_a_description_is_visible_and_a_comment_is_not():
    """The property the spec uses to tell them apart, checked against a real
    HTML parse rather than against the source text."""
    import html5lib

    from renderers import RENDERERS

    markdown, _ = mr_to_md(build(CASES["both_on_one_node"]))
    document = html5lib.parse(RENDERERS["markdown-it-py"](markdown),
                              namespaceHTMLElements=False)
    visible = "".join(visible_text(document.find("body")))
    assert "A small gadget" in visible
    assert "and a note about it" not in visible


def test_suppressing_a_description_hides_it_too():
    markdown, _ = mr_to_md(build(CASES["description"]), SUPPRESSED)
    assert "<!--markright:description" in markdown
    assert "<p " not in markdown


def test_a_suppressed_description_stays_distinct_from_a_comment():
    """Both are HTML comments in that mode, so one carries a marker."""
    source = build(CASES["both_on_one_node"])
    markdown, _ = mr_to_md(source, SUPPRESSED)
    assert markdown.count("<!--") == 2
    assert md_to_mr(markdown) == source


def test_a_description_takes_no_markup():
    """It is prose, so nothing is parsed and anything tag-shaped is escaped."""
    source = build([
        (1, "node", "Reference"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Widget"),
        (3, "metanode", "⸆ has **stars** and <b>a tag</b>"),
    ])
    markdown, _ = mr_to_md(source)
    assert "&lt;b&gt;" in markdown
    assert "<b>" not in markdown
    assert "**stars**" in markdown          # emitted as text, not as emphasis
    assert md_to_mr(markdown) == source


ON_A_HEADING = [
    ("description", "⸆ What changed, and what it cost"),
    ("comment", "⸲ a note to self"),
]


@pytest.mark.parametrize("text", [t for _, t in ON_A_HEADING],
                         ids=[n for n, _ in ON_A_HEADING])
def test_an_annotation_on_a_heading_survives(text):
    """A heading's own description is emitted directly beneath it, so when it
    comes back there is no preceding sibling for it to attach to — the heading
    itself is what it annotates. Looking only at the heading's children dropped
    it, with a "no MarkRight form" warning standing in for the loss."""
    source = build([
        (1, "node", "Release notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "metanode", text),
    ])
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


def test_it_is_not_reported_as_an_unsupported_block():
    from from_markdown import parse_markdown

    markdown, _ = mr_to_md(build([
        (1, "node", "Release notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "metanode", "⸆ A description"),
    ]))
    assert not parse_markdown(markdown).warnings


def test_a_later_sibling_still_wins_over_the_host():
    """The fallback is only for when nothing precedes it. Where a node does,
    that node is still the owner."""
    source = build([
        (1, "node", "Release notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Body"),
        (3, "metanode", "⸆ Belongs to Body"),
    ])
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


def test_an_ordinary_comment_from_elsewhere_becomes_the_comment_form():
    once = md_to_mr("Some text.\n\n<!-- someone else's note -->\n")
    assert "⸲ someone else's note" in once


def test_no_html_reaches_the_markright_side():
    for lines in CASES.values():
        markdown, _ = mr_to_md(build(lines))
        back = md_to_mr(markdown)
        for tag in ("<p ", "<!--", "-->", "&lt;", "&amp;"):
            assert tag not in back, f"{tag} leaked into MarkRight"
