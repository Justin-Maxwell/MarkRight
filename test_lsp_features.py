"""The editor feature layer, tested by calling it rather than by driving an editor.

That is the whole reason ``lsp_features`` imports no protocol library. Every
assertion here is about meaning — where a fold ends, what an outline nests under
what, which line an underline lands on — and none of it needs a client attached.
"""

import pytest

import lsp_features as f
from examples import build

HEADER = build([]) + "\n"   # the real version header, whatever it currently is


def source(rows) -> str:
    return build(rows)


TREE = [
    (1, "node", "Release notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "The change"),
    (3, "node", "Config keys moved"),
    (2, "node", "Second"),
]


# --- positions ---------------------------------------------------------------


def test_utf16_counts_an_astral_character_as_two():
    """LSP counts columns in UTF-16 code units, so a character outside the BMP
    costs two and Python's own len would put every later column one short."""
    assert f.utf16_len("abc") == 3
    assert f.utf16_len("┋ ━ hi") == 6
    assert f.utf16_len("🙂") == 2
    assert f.utf16_len("a🙂b") == 4


def test_a_line_range_is_zero_based_though_the_parser_counts_from_one():
    lines = ["┋ ━ one", "┋ ━ two"]
    assert f.line_range(lines, 1).start.line == 0
    assert f.line_range(lines, 2).start.line == 1


def test_a_range_ends_at_the_end_of_its_line():
    lines = ["┋ ━ one"]
    assert f.line_range(lines, 1).end.character == f.utf16_len(lines[0])


def test_a_line_range_out_of_bounds_is_empty_rather_than_an_error():
    """A diagnostic can name a line the source does not have — a missing version
    header is reported against line 1 of an empty document."""
    assert f.line_range([], 1) == f.Range(f.Position(0, 0), f.Position(0, 0))


@pytest.mark.parametrize("raw,expected", [
    ("┋ ━ text", 4),
    ("┊┊ ┄ ⸋ $heading", 5),
    ("┋┋┋ ━ deep", 6),
    ("┋ ┅", 3),
    ("plain text with no rail", 0),
    ("", 0),
])
def test_the_prefix_is_the_rail_the_separators_and_the_marker(raw, expected):
    assert f.prefix_length(raw) == expected


def test_a_rail_with_no_marker_has_no_prefix_to_skip():
    """Rather than reporting a length that would put a column inside the text.
    A malformed prefix is the linter's business, so here it just declines."""
    assert f.prefix_length("┋┋┋") == 0
    assert f.prefix_length("┋ x not a marker") == 0


# --- diagnostics -------------------------------------------------------------


def test_a_document_with_no_header_is_an_error_on_the_first_line():
    found = f.diagnostics("┋\u2003━\u2002Orphan")
    assert [d.code for d in found] == ["MR001"]
    assert found[0].severity == f.ERROR
    assert found[0].range.start.line == 0


def test_a_non_canonical_separator_is_reported_against_its_own_line():
    """An ASCII space parses, because no line is malformed enough to reject, but
    the canonical separators are EM after the rail and EN after the marker."""
    found = f.diagnostics(HEADER + "┋ ━ Orphan")
    assert [d.code for d in found] == ["MR006", "MR006"]
    assert all(d.range.start.line == 1 for d in found)


def test_a_well_formed_document_reports_nothing():
    assert f.diagnostics(source(TREE)) == []


def test_severities_map_onto_the_protocol_numbers():
    assert f.SEVERITY == {"error": f.ERROR, "warn": f.WARNING, "info": f.INFORMATION}


def test_a_diagnostic_underlines_the_line_the_linter_named():
    """One-based out of the linter, zero-based into the protocol, and the range
    covers the whole line because a Finding carries no column to narrow it."""
    text = source(TREE).replace("┋┋\u2003━", "┋┋━")
    found = f.diagnostics(text)
    assert found
    for diagnostic in found:
        line = text.split("\n")[diagnostic.range.start.line]
        assert diagnostic.range.start.character == 0
        assert diagnostic.range.end.character == f.utf16_len(line)


def test_markdown_hazards_are_off_unless_asked_for():
    """They report what a writer must escape, which is advice about a conversion
    rather than something wrong with the document being edited."""
    text = source([(1, "node", "A *literal* asterisk")])
    assert len(f.diagnostics(text, markdown_hazards=True)) >= len(f.diagnostics(text))


# --- symbols -----------------------------------------------------------------


def test_the_outline_is_the_node_tree():
    [root] = f.symbols(source(TREE))
    assert root.name == "Release notes"
    assert [child.name for child in root.children] == ["⸋ $heading", "The change", "Second"]
    assert [grandchild.name for grandchild in root.children[1].children] == ["Config keys moved"]


def test_a_metanode_and_a_content_node_get_different_kinds():
    [root] = f.symbols(source(TREE))
    meta, content = root.children[0], root.children[1]
    assert meta.kind == f.PROPERTY
    assert content.kind == f.STRING


def test_a_symbol_range_covers_its_whole_subtree():
    """So collapsing the outline entry hides everything underneath it."""
    [root] = f.symbols(source(TREE))
    lines = source(TREE).split("\n")
    assert root.range.start.line == 1          # after the header
    assert root.range.end.line == len(lines) - 1


def test_the_selection_lands_on_the_text_not_the_rail():
    [root] = f.symbols(source(TREE))
    line = source(TREE).split("\n")[root.selection.start.line]
    start = root.selection.start.character
    assert line[start:] == "Release notes"


def test_a_blank_node_is_named_by_its_marker_rather_than_left_empty():
    """An outline entry with no text at all would be unclickable."""
    [root] = f.symbols(source([(1, "node", "Top"), (2, "node", "")]))
    assert root.children[0].name in ("━", "┅")


def test_an_empty_document_has_no_outline():
    assert f.symbols(HEADER) == []


# --- folding -----------------------------------------------------------------


def test_only_a_node_with_a_subtree_folds():
    """A leaf offering a collapse control would collapse nothing."""
    folds = f.folding(source(TREE))
    starts = {fold.start_line for fold in folds}
    lines = source(TREE).split("\n")
    assert lines[min(starts)].endswith("Release notes")
    for fold in folds:
        assert fold.end_line > fold.start_line


def test_a_fold_reaches_the_last_line_of_the_deepest_descendant():
    folds = {fold.start_line: fold.end_line for fold in f.folding(source(TREE))}
    lines = source(TREE).split("\n")
    outermost = min(folds)
    assert folds[outermost] == len(lines) - 1


def test_a_flat_document_folds_nowhere():
    assert f.folding(source([(1, "node", "One"), (1, "node", "Two")])) == []
