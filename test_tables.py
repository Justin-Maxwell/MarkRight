"""Round-trip tests for tables.

The MarkRight shape: a title node whose own text is the table's title, holding a
column-title node marked $table, then one node per data row.

Every table carries a title node, so the container is never an empty node. A
table with nothing to say uses the placeholder, which is recognised on the way
out and suppressed rather than drawn.

A **titled** table becomes an HTML table, because that is the only place a real
<caption> element can live: a caption tag outside a table is discarded by the
HTML parser, keeping only its text. An **untitled** one stays a pipe table,
which is far easier to read. Inside an HTML block Markdown does not process
inline syntax, so cells carry HTML markup — which is an upgrade, since underline
and highlight get their own elements there instead of riding the emphasis
spellings.

The leftmost cell is the row, not a child of it — a row's first column is what
identifies it, so it is the node and the remaining cells hang beneath. The same
holds for the column titles, whose first one is the $table node itself. Neither
a row nor the header needs an empty node to hang from, and a table therefore
contains no empty nodes at all.

Markdown has neither a caption nor a headerless table, so both are conventions
and both are tested here rather than assumed.
"""

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
from to_markdown import transpile as mr_to_md

EXACT = {
    "plain": [
        (1, "node", "table title"),
        (2, "node", "Region"),
        (3, "metanode", "⸋ $table"),
        (3, "node", "Revenue"),
        (2, "node", "EU"),
        (3, "node", "1.2M"),
        (2, "node", "US"),
        (3, "node", "3.4M"),
    ],
    "alignment": [
        (1, "node", "table title"),
        (2, "node", "Left"),
        (3, "metanode", "⸋ $table"),
        (3, "node", "Middle"),
        (4, "metanode", "⸋ $center"),
        (3, "node", "Right"),
        (4, "metanode", "⸋ $right"),
        (2, "node", "a"),
        (3, "node", "b"),
        (3, "node", "c"),
    ],
    # Alignment on the leftmost column sits on the $table node itself, since
    # that node is the first column title.
    "alignment_on_the_first_column": [
        (1, "node", "table title"),
        (2, "node", "Amount"),
        (3, "metanode", "⸋ $table"),
        (3, "metanode", "⸋ $right"),
        (3, "node", "Note"),
        (2, "node", "1.2M"),
        (3, "node", "steady"),
    ],
    "no_caption": [
        (1, "node", "table title"),
        (2, "node", "One"),
        (3, "metanode", "⸋ $table"),
        (3, "node", "Two"),
        (2, "node", "1"),
        (3, "node", "2"),
    ],
    "single_column": [
        (1, "node", "table title"),
        (2, "node", "Only"),
        (3, "metanode", "⸋ $table"),
        (2, "node", "a"),
        (2, "node", "b"),
    ],
    "inline_markup_in_cells": [
        (1, "node", "table title"),
        (2, "node", "⸢Name⸣"),
        (3, "metanode", "⸋ $table"),
        (3, "node", "⸦Code⸧"),
        (2, "node", "⹙italic⹚"),
        (3, "node", "⸦make test⸧"),
    ],
    "under_a_heading": [
        (1, "node", "Report"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "table title"),
        (3, "node", "Metric"),
        (4, "metanode", "⸋ $table"),
        (4, "node", "Value"),
        (3, "node", "Uptime"),
        (4, "node", "99.9%"),
    ],
}


@pytest.mark.parametrize("name", sorted(EXACT))
def test_table_roundtrips(name):
    source = build(EXACT[name])
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


def test_a_table_contains_no_empty_nodes():
    """The point of the shape: every node in a table carries text."""
    for name, lines in EXACT.items():
        for depth, kind, text in lines:
            if kind == "node" and depth > 1:
                assert text, f"{name} has an empty node"


def test_an_untitled_table_stays_a_pipe_table():
    """The readable form, kept for every table that has nothing to caption."""
    markdown, warnings = mr_to_md(build(EXACT["plain"]))
    assert markdown.splitlines() == [
        "| Region | Revenue |",
        "| --- | --- |",
        "| EU | 1.2M |",
        "| US | 3.4M |",
    ]
    assert not warnings


def test_alignment_reaches_the_delimiter_row():
    markdown, _ = mr_to_md(build(EXACT["alignment"]))
    assert "| --- | :---: | ---: |" in markdown


def test_alignment_on_the_first_column_reaches_the_delimiter_row():
    markdown, _ = mr_to_md(build(EXACT["alignment_on_the_first_column"]))
    assert "| ---: | --- |" in markdown


TITLED = [
    (1, "node", "Quarterly ⸢results⸣"),
    (2, "node", "Region"),
    (3, "metanode", "⸋ $table"),
    (3, "node", "Revenue"),
    (4, "metanode", "⸋ $right"),
    (2, "node", "⹙EU⹚"),
    (3, "node", "1.2M"),
]


def test_a_titled_table_becomes_an_html_table():
    """The only place a real <caption> element can live."""
    markdown, warnings = mr_to_md(build(TITLED))
    assert markdown.splitlines() == [
        "<table>",
        "<caption>Quarterly <strong>results</strong></caption>",
        '<tr><th>Region</th><th align="right">Revenue</th></tr>',
        "<tr><td><em>EU</em></td><td>1.2M</td></tr>",
        "</table>",
    ]
    assert not warnings
    assert md_to_mr(markdown) == build(TITLED)


def test_html_cells_carry_html_markup():
    """Markdown does not process inline syntax inside an HTML block, so cell
    markup has to be HTML. Which element underline and highlight take there is
    the dedicated-marks switch — see test_html_keywords.py."""
    markdown, _ = mr_to_md(build([
        (1, "node", "Formats"),
        (2, "node", "Kind"),
        (3, "metanode", "⸋ $table"),
        (2, "node", "⸢bold⸣ ⹙italic⹚ ⸡struck⸠ ⸦code⸧"),
    ]))
    assert "<strong>bold</strong>" in markdown
    assert "<em>italic</em>" in markdown
    assert "<s>struck</s>" in markdown
    assert "<code>code</code>" in markdown


def test_the_placeholder_title_is_never_drawn():
    """A placeholder that rendered would put the words above every untitled
    table, which is noise rather than a caption."""
    markdown, _ = mr_to_md(build(EXACT["plain"]))
    assert "table title" not in markdown
    assert "caption" not in markdown


def test_headerless_table_warns_and_still_emits_a_table():
    """GFM has no headerless form, so an empty header row is the only way to
    keep it a table at all. The $table node carries no text and no children,
    which is what distinguishes it from a first column title."""
    source = build([
        (1, "node", "table title"),
        (2, "node", ""),
        (3, "metanode", "⸋ $table"),
        (2, "node", "a"),
        (3, "node", "b"),
    ])
    markdown, warnings = mr_to_md(source)
    assert any("no column titles" in w for w in warnings)
    assert "| a | b |" in markdown


def test_row_longer_than_the_header_warns():
    """Error tolerance says a mismatched row is data, but GFM renderers drop the
    surplus, so the loss is reported rather than hidden."""
    source = build([
        (1, "node", "table title"),
        (2, "node", "One"),
        (3, "metanode", "⸋ $table"),
        (2, "node", "a"),
        (3, "node", "b"),
    ])
    _, warnings = mr_to_md(source)
    assert any("drop the surplus" in w for w in warnings)


def test_pipe_in_a_cell_is_escaped():
    source = build([
        (1, "node", "table title"),
        (2, "node", "Expression"),
        (3, "metanode", "⸋ $table"),
        (2, "node", "a | b"),
    ])
    markdown, _ = mr_to_md(source)
    assert r"a \| b" in markdown
    assert md_to_mr(markdown) == source


def test_pipe_tables_cannot_span_columns():
    """MultiMarkdown spells a colspan `||`. In a GFM table that is not a span —
    it is simply an empty cell, so the syntax is inert rather than harmful."""
    from renderers import RENDERERS

    rendered = RENDERERS["markdown-it-py"](
        "| A | B | C |\n| --- | --- | --- |\n| spans two || c |\n"
    )
    assert "colspan" not in rendered
    assert "<td></td>" in rendered


def test_no_flavour_caption_syntax_survives_a_gfm_table():
    """Why a titled table is an HTML table rather than a pipe table with a
    caption line: every pipe-compatible spelling was measured and all fail.
    Pandoc's leaves visible junk, MultiMarkdown's is read as data, and a bare
    <caption> tag is discarded by the HTML parser, keeping only its text."""
    from renderers import RENDERERS

    pandoc_style = RENDERERS["markdown-it-py"](
        "| A |\n| --- |\n| a |\n\n: The caption\n"
    )
    assert "<p>: The caption</p>" in pandoc_style

    multimarkdown_style = RENDERERS["markdown-it-py"](
        "| A | B |\n| --- | --- |\n| a | b |\n[The caption]\n"
    )
    assert "<td>[The caption]</td>" in multimarkdown_style


def test_html_tables_are_the_only_route_to_a_caption_element_or_a_span():
    """Kept as the record of what an HTML table would buy, if the pipe form is
    ever traded away for it. Note GitHub strips these attributes outside
    repository files, so even this route is context-dependent."""
    from renderers import RENDERERS

    rendered = RENDERERS["markdown-it-py"](
        '<table>\n<caption>The caption</caption>\n'
        '<tr><td colspan="2">spans two</td></tr>\n</table>'
    )
    assert "<caption>The caption</caption>" in rendered
    assert 'colspan="2"' in rendered


def test_a_bare_caption_tag_does_not_survive_html_parsing():
    """The measurement that decided the HTML-table route. A caption element
    outside a table is discarded by the tree-construction algorithm a browser
    follows — only its text survives, as ordinary body text."""
    import html5lib

    table = "<table><tr><td>a</td></tr></table>"
    loose = html5lib.parse(table + "<caption>Title</caption>",
                           namespaceHTMLElements=False)
    inside = html5lib.parse("<table><caption>Title</caption><tr><td>a</td></tr></table>",
                            namespaceHTMLElements=False)
    assert len(list(loose.iter("caption"))) == 0
    assert len(list(inside.iter("caption"))) == 1


def test_a_paragraph_before_a_table_is_read_as_its_caption():
    """The documented cost of carrying a caption at all: Markdown has nowhere
    else to put one, and the blank line cannot be dropped to bind them, so a
    genuine paragraph there is claimed by the table. No text is lost, and the
    shape is stable across further trips."""
    once = md_to_mr("Just a paragraph.\n\n| A |\n| --- |\n| 1 |\n")
    assert "Just a paragraph." in once
    markdown, _ = mr_to_md(once)
    assert md_to_mr(markdown) == once
