"""Round-trip tests for block-level constructs."""

import pytest

from examples import build
from from_markdown import transpile as md_to_mr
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
