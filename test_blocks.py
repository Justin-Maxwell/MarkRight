"""Round-trip tests for block-level constructs."""

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
from lint import lint
from markright import MARK_BLANK
from to_markdown import transpile as mr_to_md

EXACT = {
    # A fence is one node whose further lines are hard breaks — MarkRight is one
    # line per node, so a newline cannot live inside node text.
    "fenced_code_with_language": [
        (1, "node", "Notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "def greet(name):"),
        (2, "hard", "    return f'hi {name}'"),
        (3, "metanode", "⸋ $blockcode=python"),
    ],
    "fenced_code_bare": [
        (1, "node", "Notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "plain text"),
        (2, "hard", "  indented"),
        (2, "hard", ""),
        (2, "hard", "after a blank line"),
        (3, "metanode", "⸋ $blockcode"),
    ],
    "code_inside_a_list_item": [
        (1, "node", "Notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Run this"),
        (3, "node", "make test"),
        (4, "metanode", "⸋ $blockcode=sh"),
    ],
    # Every item a checkbox, so the subtree form carries it.
    "checkbox_list_wholesale": [
        (1, "node", "Todo"),
        (2, "metanode", "⸋ $heading"),
        (2, "metanode", "⸋ $checkbox-list"),
        (2, "node", "Write the reader"),
        (3, "metanode", "⸋ $checked"),
        (2, "node", "Write the writer"),
    ],
    # A mix cannot use the subtree form — a list keyword cannot say "some of
    # these" — so the per-node form survives untouched.
    "checkbox_mixed_with_plain_items": [
        (1, "node", "Todo"),
        (2, "metanode", "⸋ $heading"),
        (2, "metanode", "⸋ $unordered-list"),
        (2, "node", "A plain item"),
        (2, "node", "A checked one"),
        (3, "metanode", "⸋ $checked"),
    ],
    "checkbox_list_nested": [
        (1, "node", "Todo"),
        (2, "metanode", "⸋ $heading"),
        (2, "metanode", "⸋ $checkbox-list"),
        (2, "node", "Parent task"),
        (3, "metanode", "⸋ $checkbox-list"),
        (3, "node", "Child task"),
        (4, "metanode", "⸋ $checked"),
    ],
    # An item the author opened and left empty. Markdown has a spelling for this
    # one — a bare bullet — so it survives the trip out and back.
    "blank_item_in_a_list": [
        (1, "node", "Notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "metanode", "⸋ $unordered-list"),
        (2, "node", "a"),
        (2, "blank", ""),
        (2, "node", "c"),
    ],
    "blockquote_single_paragraph": [
        (1, "node", "Notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Someone said this once."),
        (3, "metanode", "⸋ $blockquote"),
    ],
    "blockquote_with_a_child": [
        (1, "node", "Notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "First quoted line."),
        (3, "metanode", "⸋ $blockquote"),
        (3, "node", "Second quoted line."),
    ],
}

# The per-node checkbox form settles into the subtree form whenever every
# sibling carries it. Nothing is lost: the two say the same thing, and the
# subtree form is the terser of the two.
CANONICALISED = {
    "all_per_node_checkboxes": (
        [
            (1, "node", "Todo"),
            (2, "metanode", "⸋ $heading"),
            (2, "node", "Write the reader"),
            (3, "metanode", "⸋ $checked"),
            (2, "node", "Write the writer"),
            (3, "metanode", "⸋ $checkbox"),
        ],
        EXACT["checkbox_list_wholesale"],
    ),
    "nested_per_node_checkboxes": (
        [
            (1, "node", "Todo"),
            (2, "metanode", "⸋ $heading"),
            (2, "node", "Parent task"),
            (3, "metanode", "⸋ $checkbox"),
            (3, "node", "Child task"),
            (4, "metanode", "⸋ $checked"),
        ],
        EXACT["checkbox_list_nested"],
    ),
}


@pytest.mark.parametrize("name", sorted(EXACT))
def test_block_roundtrip(name):
    source = build(EXACT[name])
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


@pytest.mark.parametrize("name", sorted(CANONICALISED))
def test_block_canonicalises(name):
    written, expected = CANONICALISED[name]
    markdown, _ = mr_to_md(build(written))
    assert md_to_mr(markdown) == build(expected)


def test_code_block_content_is_verbatim():
    """Markup inside a fence is text, not markup — the brackets must survive."""
    source = build([
        (1, "node", "⸢not bold⸣ and ⹙not italic⹚"),
        (2, "metanode", "⸋ $blockcode"),
    ])
    markdown, _ = mr_to_md(source)
    assert "⸢not bold⸣" in markdown
    assert "**" not in markdown


def test_blockquote_marker_survives_a_blank_line():
    """A bare blank line ends a quote, so the separator needs its own marker."""
    source = build([
        (1, "node", "First quoted line."),
        (2, "metanode", "⸋ $blockquote"),
        (2, "node", "Second quoted line."),
    ])
    markdown, _ = mr_to_md(source)
    assert "\n>\n" in markdown


EMPTY_FROM_MARKDOWN = {
    "list item":     "- a\n-\n- c\n",
    "ordered item":  "1. a\n2.\n",
    "checkbox":      "- [ ] a\n- [ ]\n",
    "heading":       "#\n\ntext\n",
    "code fence":    "```\n\n```\n",
    "fence opening on a blank line": "```\n\nfoo\n```\n",
    "html summary":  "<details><summary></summary>body</details>\n",
    "html cell":     "<table><tr><td>a</td><td></td></tr></table>\n",
}
# Raw <ul> is not a construct the HTML path reads at all — a non-empty one
# produces an empty document too — so it has no empty case to mark.


@pytest.mark.parametrize("name", sorted(EMPTY_FROM_MARKDOWN))
def test_an_empty_block_the_author_wrote_is_marked_blank(name):
    """Widened past tables. Every construct that can arrive empty from Markdown
    is written ┅, so nothing downstream has to tell a written blank from a lost
    one. The builder's own scaffolding is constructed directly rather than
    through attach(), which is what keeps it out of this."""
    source = md_to_mr(EMPTY_FROM_MARKDOWN[name])
    assert MARK_BLANK in source
    assert not [f for f in lint(source) if f.code == "MR008"]


def test_an_unmarked_empty_content_node_is_an_error():
    """The point of widening: ┅ exists, so a bare ━ with nothing after it is a
    defect the linter fails on rather than a question it raises. `cli.py lint`
    exits non-zero on an error without needing --strict."""
    empty = [f for f in lint(build([(1, "node", "Notes"), (2, "node", "")]))
             if f.code == "MR008"]
    assert [f.severity for f in empty] == ["error"]
    assert MARK_BLANK in empty[0].message


@pytest.mark.parametrize("kind", ["metanode", "soft", "hard"])
def test_only_content_nodes_are_held_to_it(kind):
    """Nothing else has a blank spelling — ┈ is held in reserve rather than
    spent on a metanode, and neither break marker has a variant — so an empty
    one stays a warning rather than a defect its author cannot fix."""
    empty = [f for f in lint(build([(1, "node", "Notes"), (2, kind, "")]))
             if f.code == "MR008"]
    assert [f.severity for f in empty] == ["warn"]


def test_a_blank_list_item_survives_where_markdown_can_hold_one():
    """A bare bullet is Markdown's spelling of an empty block, and ┅ round-trips
    through it byte for byte. Markdown has no spelling for an empty paragraph,
    so a blank node outside a list is still lost on the way out — as it was
    before ┅, which changed the MarkRight side of that and not the Markdown."""
    source = build(EXACT["blank_item_in_a_list"])
    markdown, warnings = mr_to_md(source)
    assert markdown.splitlines() == ["# Notes", "", "- a", "- ", "- c"]
    assert not warnings
    assert md_to_mr(markdown) == source


# --- a list at the top level -------------------------------------------------
#
# A list is explicit hierarchy, so it needs a level of its own. Its items are
# children of a container, and the container is blank because a Markdown list
# carries no title — ┅, exactly as an untitled table's container is.
#
# Without that level the items landed as roots, indistinguishable from
# paragraphs, and every bullet was lost with no warning: a document went in as a
# list and came back as prose.

LISTS = {
    "bulleted":  "- alpha\n- beta",
    "ordered":   "1. one\n1. two",
    "tasks":     "- [ ] todo\n- [x] done",
    "nested":    "- outer\n  - inner",
    "mixed":     "- a\n  - b\n- c",
}


@pytest.mark.parametrize("name", sorted(LISTS))
def test_a_top_level_list_survives_the_round_trip(name):
    markdown = LISTS[name]
    source = md_to_mr(markdown)
    back, warnings = mr_to_md(source)
    assert back.strip() == markdown
    assert not warnings


@pytest.mark.parametrize("name", sorted(LISTS))
def test_a_top_level_list_lints_clean(name):
    assert [f.code for f in lint(md_to_mr(LISTS[name])) if f.severity == "error"] == []


def test_the_container_is_a_blank_node_carrying_the_keyword():
    lines = md_to_mr(LISTS["bulleted"]).splitlines()[1:]
    assert lines[0].endswith(MARK_BLANK)            # ┅, the container
    assert lines[1].endswith("⸋ $unordered-list")   # the keyword, on the container
    assert lines[2].endswith("alpha")               # items are its children
    assert lines[3].endswith("beta")


def test_the_items_are_one_level_below_the_container():
    from lsp_edits import read_line
    depths = [read_line(line)[0] for line in md_to_mr(LISTS["bulleted"]).splitlines()[1:]]
    assert depths == [1, 2, 2, 2]


def test_an_ordered_list_keeps_its_numbering():
    """The bullet is the one thing a node line cannot carry, so it has to come
    from the container's keyword."""
    lines = md_to_mr(LISTS["ordered"]).splitlines()[1:]
    assert lines[1].endswith("⸋ $ordered-list")


def test_a_task_list_keeps_its_boxes():
    source = md_to_mr(LISTS["tasks"])
    assert "⸋ $checkbox-list" in source
    assert "⸋ $checked" in source


def test_the_container_never_renders_a_line_of_its_own():
    """Emitting it would put an empty paragraph before a top-level list, and an
    empty bullet before a nested one."""
    for markdown in LISTS.values():
        back, _ = mr_to_md(md_to_mr(markdown))
        assert back == back.strip()
        assert "\n- \n" not in back and not back.startswith("- \n")


def test_a_list_and_a_paragraph_are_no_longer_the_same_document():
    """They used to be. Two bullets and two paragraphs both flattened to two
    root nodes, so whatever came back was wrong for one of them."""
    assert md_to_mr("- alpha\n- beta") != md_to_mr("alpha\n\nbeta")


def test_a_node_with_text_still_renders_itself():
    """Only a blank container is suppressed. A real node whose children happen
    to be a list is a different thing and keeps its own line."""
    source = build([(1, "node", "Shopping"), (2, "metanode", "⸋ $unordered-list"),
                    (2, "node", "milk"), (2, "node", "eggs")])
    markdown, _ = mr_to_md(source)
    assert markdown.splitlines()[0] == "Shopping"
    assert "- milk" in markdown
