"""Round-trip tests for tables.

The MarkRight shape: a container node marked $table, whose own text is the
table's caption, holding a row of column titles and then one node per data row.

**The keyword sits on the container**, which is the thing it describes. It used
to sit on the first column title, which made a table-level fact the property of
one cell — and left column alignment fighting it for the same node.

The column titles are the **first child**. A table with no column titles at all
says so on the container, `$table=headerless`, rather than by leaving a node
empty. So the header row and a data row are the same kind of thing structurally,
and nothing in a table means something by being blank.

An untitled table's container is written ┅ — blank because there is no caption
to give. It used to carry the placeholder string "table title", present only so
the container would not be an empty node, and suppressed on the way out.

A **titled** table becomes an HTML table, because that is the only place a real
<caption> element can live: a caption tag outside a table is discarded by the
HTML parser, keeping only its text. An **untitled** one stays a pipe table,
which is far easier to read. Inside an HTML block Markdown does not process
inline syntax, so cells carry HTML markup — which is an upgrade, since underline
and highlight get their own elements there instead of riding the emphasis
spellings.

The leftmost cell is the row, not a child of it — a row's first column is what
identifies it, so it is the node and the remaining cells hang beneath. That
holds for the column titles too, whose first one is the header row node itself.
Neither a row nor the header needs an empty node to hang from.

A cell the author wrote and left empty is written ┅ rather than ━ with nothing
after it, so a table contains no unmarked empty nodes at all.

Markdown has neither a caption nor a headerless table, so both are conventions
and both are tested here rather than assumed.
"""

import pathlib

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
from lint import lint
from markright import MARK_BLANK
from to_markdown import transpile as mr_to_md

# Three columns and three rows throughout. Two of anything cannot tell "the
# first one and all the rest" from "the first one and the second one" — with a
# single further column there is no way to see whether the code handles further
# columns uniformly or merely handles exactly one. The third is what makes the
# middle-against-last distinction observable, and every one of these fixtures
# has positions that mean different things: the leftmost cell is the row node,
# the ones beyond it hang beneath.
EXACT = {
    "plain": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Region"),
        (3, "node", "Revenue"),
        (3, "node", "Change"),
        (2, "node", "EU"),
        (3, "node", "1.2M"),
        (3, "node", "+8%"),
        (2, "node", "US"),
        (3, "node", "3.4M"),
        (3, "node", "+2%"),
        (2, "node", "APAC"),
        (3, "node", "0.9M"),
        (3, "node", "−4%"),
    ],
    "alignment": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Left"),
        (3, "node", "Middle"),
        (4, "metanode", "⸋ $center"),
        (3, "node", "Right"),
        (4, "metanode", "⸋ $right"),
        (2, "node", "a"),
        (3, "node", "b"),
        (3, "node", "c"),
        (2, "node", "d"),
        (3, "node", "e"),
        (3, "node", "f"),
        (2, "node", "g"),
        (3, "node", "h"),
        (3, "node", "i"),
    ],
    # Alignment on the leftmost column sits on the header row node, since that
    # node is also the first column title. Nothing else competes for it now.
    # All three columns are aligned, so a rule that reached only the first or
    # only the last would show up.
    "alignment_on_the_first_column": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Amount"),
        (3, "metanode", "⸋ $right"),
        (3, "node", "Share"),
        (4, "metanode", "⸋ $center"),
        (3, "node", "Note"),
        (2, "node", "1.2M"),
        (3, "node", "41%"),
        (3, "node", "steady"),
        (2, "node", "3.4M"),
        (3, "node", "48%"),
        (3, "node", "climbing"),
        (2, "node", "0.9M"),
        (3, "node", "11%"),
        (3, "node", "slipping"),
    ],
    "no_caption": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "One"),
        (3, "node", "Two"),
        (3, "node", "Three"),
        (2, "node", "1"),
        (3, "node", "2"),
        (3, "node", "3"),
        (2, "node", "4"),
        (3, "node", "5"),
        (3, "node", "6"),
        (2, "node", "7"),
        (3, "node", "8"),
        (3, "node", "9"),
    ],
    # One column is the point of this one, so the width stays at one. Three rows
    # still, to show the rows are handled uniformly.
    "single_column": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Only"),
        (2, "node", "a"),
        (2, "node", "b"),
        (2, "node", "c"),
    ],
    # ┅ where the author wrote a column title and left it empty. The borderless
    # layout this project's own README uses. Three blanks rather than two is
    # what would have exposed the original defect properly: the old suppression
    # covered the container and nothing hanging off it, so two blanks produced
    # one warning and three produce two.
    "blank_column_titles": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "blank", ""),
        (3, "blank", ""),
        (3, "blank", ""),
        (2, "node", "a"),
        (3, "node", "b"),
        (3, "node", "c"),
        (2, "node", "d"),
        (3, "node", "e"),
        (3, "node", "f"),
        (2, "node", "g"),
        (3, "node", "h"),
        (3, "node", "i"),
    ],
    # A blank in each of the three positions that mean different things: the
    # leftmost cell which is the row node itself, a middle cell, and the last.
    "blank_cell_in_a_row": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "One"),
        (3, "node", "Two"),
        (3, "node", "Three"),
        (2, "blank", ""),
        (3, "node", "b"),
        (3, "node", "c"),
        (2, "node", "d"),
        (3, "blank", ""),
        (3, "node", "f"),
        (2, "node", "g"),
        (3, "node", "h"),
        (3, "blank", ""),
    ],
    "inline_markup_in_cells": [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "⸢Name⸣"),
        (3, "node", "⸦Code⸧"),
        (3, "node", "⹛Note⹜"),
        (2, "node", "⹙italic⹚"),
        (3, "node", "⸦make test⸧"),
        (3, "node", "⸤highlighted⸥"),
        (2, "node", "⸡struck⸠"),
        (3, "node", "⸦make lint⸧"),
        (3, "node", "plain"),
        (2, "node", "⸢bold⸣"),
        (3, "node", "⸦make check⸧"),
        (3, "node", "⹙also italic⹚"),
    ],
    "under_a_heading": [
        (1, "node", "Report"),
        (2, "metanode", "⸋ $heading"),
        (2, "blank", ""),
        (3, "metanode", "⸋ $table"),
        (3, "node", "Metric"),
        (4, "node", "Value"),
        (4, "node", "Target"),
        (3, "node", "Uptime"),
        (4, "node", "99.9%"),
        (4, "node", "99.5%"),
        (3, "node", "Latency"),
        (4, "node", "42ms"),
        (4, "node", "50ms"),
        (3, "node", "Errors"),
        (4, "node", "0.01%"),
        (4, "node", "0.10%"),
    ],
}

# Declared on the container, so it needs no empty node to say it. GFM has no
# headerless form, so this one cannot round-trip — it is tested on its own.
HEADERLESS = [
    (1, "blank", ""),
    (2, "metanode", "⸋ $table=headerless"),
    (2, "node", "a"),
    (3, "node", "b"),
    (3, "node", "c"),
    (2, "node", "d"),
    (3, "node", "e"),
    (3, "node", "f"),
    (2, "node", "g"),
    (3, "node", "h"),
    (3, "node", "i"),
]


@pytest.mark.parametrize("name", sorted(EXACT))
def test_table_roundtrips(name):
    source = build(EXACT[name])
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


def test_a_table_contains_no_unmarked_empty_nodes():
    """The shape's payoff, now unconditional: a node either carries text or is
    written ┅. Nothing in a table means anything by being an empty ━, so MR008
    needs no exception carved for tables."""
    for name, lines in list(EXACT.items()) + [("headerless", HEADERLESS)]:
        for depth, kind, text in lines:
            if kind == "node" and depth > 1:
                assert text, f"{name} has an empty ━ node"


def test_an_untitled_table_stays_a_pipe_table():
    """The readable form, kept for every table that has nothing to caption."""
    markdown, warnings = mr_to_md(build(EXACT["plain"]))
    assert markdown.splitlines() == [
        "| Region | Revenue | Change |",
        "| --- | --- | --- |",
        "| EU | 1.2M | +8% |",
        "| US | 3.4M | +2% |",
        "| APAC | 0.9M | −4% |",
    ]
    assert not warnings


def test_alignment_reaches_the_delimiter_row():
    markdown, _ = mr_to_md(build(EXACT["alignment"]))
    assert "| --- | :---: | ---: |" in markdown


def test_alignment_on_the_first_column_reaches_the_delimiter_row():
    """All three columns are aligned differently, so a rule that reached only
    the first, or only the ones hanging beneath it, would show here."""
    markdown, _ = mr_to_md(build(EXACT["alignment_on_the_first_column"]))
    assert "| ---: | :---: | --- |" in markdown


TITLED = [
    (1, "node", "Quarterly ⸢results⸣"),
    (2, "metanode", "⸋ $table"),
    (2, "node", "Region"),
    (3, "node", "Revenue"),
    (4, "metanode", "⸋ $right"),
    (3, "node", "Change"),
    (4, "metanode", "⸋ $center"),
    (2, "node", "⹙EU⹚"),
    (3, "node", "1.2M"),
    (3, "node", "+8%"),
    (2, "node", "⹙US⹚"),
    (3, "node", "3.4M"),
    (3, "node", "+2%"),
    (2, "node", "⹙APAC⹚"),
    (3, "node", "0.9M"),
    (3, "node", "−4%"),
]


def test_a_titled_table_becomes_an_html_table():
    """The only place a real <caption> element can live."""
    markdown, warnings = mr_to_md(build(TITLED))
    assert markdown.splitlines() == [
        "<table>",
        "<caption>Quarterly <strong>results</strong></caption>",
        '<tr><th>Region</th><th align="right">Revenue</th>'
        '<th align="center">Change</th></tr>',
        "<tr><td><em>EU</em></td><td>1.2M</td><td>+8%</td></tr>",
        "<tr><td><em>US</em></td><td>3.4M</td><td>+2%</td></tr>",
        "<tr><td><em>APAC</em></td><td>0.9M</td><td>−4%</td></tr>",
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
        (2, "metanode", "⸋ $table"),
        (2, "node", "Kind"),
        (3, "node", "Second"),
        (3, "node", "Third"),
        (2, "node", "⸢bold⸣ ⹙italic⹚ ⸡struck⸠ ⸦code⸧"),
        (3, "node", "⸢also bold⸣"),
        (3, "node", "⹙also italic⹚"),
        (2, "node", "⸡also struck⸠"),
        (3, "node", "⸦also code⸧"),
        (3, "node", "plain"),
    ]))
    assert "<strong>bold</strong>" in markdown
    assert "<em>italic</em>" in markdown
    assert "<s>struck</s>" in markdown
    assert "<code>code</code>" in markdown


def test_an_untitled_table_draws_no_caption():
    """A blank container is a table with nothing to caption, and that is what it
    draws. There is no placeholder string left to leak into the output."""
    markdown, _ = mr_to_md(build(EXACT["plain"]))
    assert "table title" not in markdown
    assert "caption" not in markdown


def test_headerless_is_declared_rather_than_left_empty():
    """The last convention removed. A table with no column titles says so on its
    container instead of leaving a node empty and hoping a reader infers it."""
    source = build(HEADERLESS)
    assert MARK_BLANK in source
    assert "$table=headerless" in source
    assert not [f for f in lint(source) if f.code == "MR008"]

    markdown, warnings = mr_to_md(source)
    assert any("no column titles" in w for w in warnings)
    assert "| a | b |" in markdown


def test_a_blank_column_title_survives_the_trip_from_markdown():
    """The borderless layout: GFM `| | | |` is three column titles the author
    left empty on purpose. All three are written ┅, and all three come back —
    two would not show whether the ones beyond the first are handled alike."""
    once = md_to_mr("| | | |\n| --- | --- | --- |\n| a | b | c |\n")
    assert once.count(MARK_BLANK) == 4        # the container, and all three titles
    markdown, warnings = mr_to_md(once)
    assert not warnings
    assert md_to_mr(markdown) == once


def test_a_single_blank_column_title_is_not_a_headerless_table():
    """The case the shape could not express before ┅. One column whose title is
    deliberately empty was indistinguishable from a table with no column titles
    at all, so the trip out lost the column and warned about doing it."""
    once = md_to_mr("| |\n| --- |\n| a |\n| b |\n| c |\n")
    markdown, warnings = mr_to_md(once)
    assert not warnings
    assert md_to_mr(markdown) == once


def test_a_blank_title_and_a_declared_headerless_are_different_documents():
    """┅ against $table=headerless. Only the second has no column titles, and
    only the second warns on the way out."""
    blank_title = build([
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "blank", ""),
        (3, "blank", ""),
        (3, "blank", ""),
        (2, "node", "a"),
        (3, "node", "b"),
        (3, "node", "c"),
    ])
    assert blank_title != build(HEADERLESS)

    _, blank = mr_to_md(blank_title)
    _, missing = mr_to_md(build(HEADERLESS))
    assert not blank
    assert any("no column titles" in w for w in missing)


def test_a_blank_cell_does_not_warn_where_an_accidental_empty_does():
    """Why ┅ earns a glyph. Without it the linter had to infer which empty nodes
    were meant, and inference is what got the borderless tables wrong: one MR008
    per table, on the second column title, because the suppression covered the
    $table node and none of the titles hanging off it."""
    def codes(source):
        return [f.code for f in lint(source)]

    assert "MR008" not in codes(build(EXACT["blank_column_titles"]))
    assert "MR008" not in codes(build(EXACT["blank_cell_in_a_row"]))
    assert "MR008" in codes(build([(1, "node", "Notes"), (2, "node", "")]))


def test_the_readme_tables_lint_clean():
    """The document the defect was found in: four borderless two-column tables,
    which produced one MR008 each before ┅ existed."""
    readme = pathlib.Path(__file__).with_name("README.md").read_text(encoding="utf-8")
    assert not [f for f in lint(md_to_mr(readme)) if f.code == "MR008"]


def test_row_longer_than_the_header_warns():
    """Error tolerance says a mismatched row is data, but GFM renderers drop the
    surplus, so the loss is reported rather than hidden."""
    source = build([
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "One"),
        (2, "node", "a"),
        (3, "node", "b"),
        (3, "node", "c"),
    ])
    _, warnings = mr_to_md(source)
    assert any("drop the surplus" in w for w in warnings)


def test_pipe_in_a_cell_is_escaped():
    """A pipe in each of the three positions: the row node, a middle cell, and
    the last one."""
    source = build([
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Expression"),
        (3, "node", "Meaning"),
        (3, "node", "Note"),
        (2, "node", "a | b"),
        (3, "node", "c | d"),
        (3, "node", "e | f"),
        (2, "node", "g"),
        (3, "node", "h"),
        (3, "node", "i"),
    ])
    markdown, _ = mr_to_md(source)
    assert markdown.count(r"\|") == 3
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
