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


def test_a_diagnostic_underlines_the_characters_it_is_about():
    """The linter places its own columns, so a separator finding underlines the
    separator rather than the line it sits on."""
    text = source(TREE).replace("┋┋\u2003━", "┋┋ ━", 1)
    [finding] = [d for d in f.diagnostics(text) if d.code == "MR006"]
    line = text.split("\n")[finding.range.start.line]
    start, end = finding.range.start.character, finding.range.end.character
    assert line[start:end] == " "


def test_a_finding_with_no_column_still_covers_the_whole_line():
    """A missing version header has no position to point at, and inventing one
    would be worse than underlining everything."""
    [finding] = f.diagnostics("┋\u2003━\u2002Orphan")
    assert finding.code == "MR001"
    assert finding.range.start.character == 0
    assert finding.range.end.character == f.utf16_len("┋\u2003━\u2002Orphan")


def test_a_keyword_finding_underlines_the_keyword():
    text = source([(1, "node", "Widget"), (2, "metanode", "⸋ $nonsense")])
    [finding] = [d for d in f.diagnostics(text) if d.code == "MR014"]
    line = text.split("\n")[finding.range.start.line]
    assert line[finding.range.start.character:finding.range.end.character] == "$nonsense"


def test_a_column_is_converted_into_utf16_units():
    """The linter counts code points; the protocol counts UTF-16. An astral
    character ahead of a finding is where the two part company."""
    text = source([(1, "node", "🙂 ⸢unpaired")])
    [finding] = [d for d in f.diagnostics(text) if d.code == "MR015"]
    line = text.split("\n")[finding.range.start.line]
    # Slicing the Python string by a UTF-16 offset lands one character late,
    # because the emoji ahead of it counts twice on the wire and once here.
    assert line[finding.range.start.character:finding.range.end.character] != "⸢"
    encoded = line.encode("utf-16-le")
    sliced = encoded[finding.range.start.character * 2:finding.range.end.character * 2]
    assert sliced.decode("utf-16-le") == "⸢"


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


# --- semantic tokens ---------------------------------------------------------


def typed(source_text: str, line: int) -> list[tuple[str, str]]:
    """The tokens of one line as (type name, the characters they cover)."""
    raw = source_text.split("\n")[line]
    out = []
    for token in f.tokens(source_text):
        if token.line != line:
            continue
        encoded = raw.encode("utf-16-le")
        covered = encoded[token.start * 2:(token.start + token.length) * 2]
        out.append((f.TOKEN_TYPES[token.type], covered.decode("utf-16-le")))
    return out


def test_the_legend_takes_the_inline_kinds_from_the_table_that_defines_them():
    """So a kind added to INLINE_PAIRS cannot be silently missing here."""
    from markright import INLINE_PAIRS
    for kind, _, _ in INLINE_PAIRS:
        assert kind in f.TOKEN_TYPES
    assert len(set(f.TOKEN_TYPES)) == len(f.TOKEN_TYPES)


def test_the_rail_and_the_marker_are_tokenised_apart():
    [rail, marker, *_] = typed(source([(1, "node", "Widget")]), 1)
    assert rail == ("comment", "┋")
    assert marker == ("operator", "━")


def test_a_deeper_rail_is_one_token_not_several():
    """Three glyphs of rail are one run, so a client draws it once."""
    text = source([(1, "node", "A"), (2, "node", "B"), (3, "node", "C")])
    assert typed(text, 3)[0] == ("comment", "┋┋┋")


def test_a_sigil_and_its_keyword_get_their_own_types():
    kinds = dict(typed(source([(1, "node", "W"), (2, "metanode", "⸋ $heading")]), 2))
    assert kinds["decorator"] == "⸋"
    assert kinds["keyword"] == "$heading"


def test_an_inline_span_is_content_between_two_delimiters():
    tokens = typed(source([(1, "node", "A ⸢bold⸣ end")]), 1)
    assert ("bold", "bold") in tokens
    assert tokens.count(("operator", "⸢")) == 1
    assert tokens.count(("operator", "⸣")) == 1


def test_crossing_spans_still_produce_disjoint_tokens():
    """MarkRight allows ⸤a ⹙b⸥ c⹚ to cross; LSP requires tokens not to overlap.
    Painting resolves that without rejecting anything the language allows."""
    text = source([(1, "node", "⸤a ⹙b⸥ c⹚")])
    spans = [(t.start, t.start + t.length) for t in f.tokens(text) if t.line == 1]
    for (_, end), (start, _) in zip(spans, spans[1:]):
        assert end <= start


def test_the_innermost_span_is_the_one_left_showing():
    assert ("italic", "b") in typed(source([(1, "node", "⸤a ⹙b⹚ c⸥")]), 1)


def test_an_escape_is_highlighted_wherever_it_sits():
    """It is the one character whose whole job is to be noticed by a reader."""
    assert ("macro", "␛") in typed(source([(1, "node", "a ␛⸢ b")]), 1)


def test_an_escaped_delimiter_opens_no_span():
    tokens = typed(source([(1, "node", "␛⸢not bold⸣")]), 1)
    assert not any(kind == "bold" for kind, _ in tokens)


def test_a_description_is_painted_as_prose_not_markup():
    """It takes no markup, so nothing in it should be coloured as though it did."""
    kinds = dict(typed(source([(1, "node", "W"), (2, "metanode", "⸆ a ⸢b⸣ c")]), 2))
    assert kinds["decorator"] == "⸆"
    assert kinds["comment"] == " a ⸢b⸣ c"      # from the sigil to the end


def test_an_empty_line_contributes_no_tokens():
    assert [t for t in f.tokens(source(TREE) + "\n\n") if t.line > 5] == []


def test_the_painter_agrees_with_the_parser_about_what_is_a_span():
    """The highlighter pairs delimiters over the source, the transpiler pairs
    them over resolved text. They read the same tables and the same scan, and
    this is what would catch it if they ever stopped agreeing."""
    from markright import parse_inline, source_spans
    for text in ["a ⸢b⸣ c", "⸤a ⹙b⸥ c⹚", "␛⸢x⸣", "⸉t⸈k⸊", "no spans",
                 "⸢a ⸢b⸣ c⸣", "unpaired ⸢", "␛␛⸢real⸣"]:
        assert ([s.kind for s in source_spans(text)]
                == [s.kind for s in parse_inline(text).spans]), text


# --- hover -------------------------------------------------------------------


def at(source_text: str, line: int, column: int):
    """Hover at a code-point column, converted the way a client would send it."""
    raw = source_text.split("\n")[line]
    return f.hover(source_text, line, f.utf16_len(raw[:column]))


def test_hovering_the_rail_gives_the_depth_and_the_weight():
    text = source([(1, "node", "A"), (2, "node", "B")])
    assert "depth 2" in at(text, 2, 0).contents
    assert "heavy" in at(text, 2, 0).contents


def test_hovering_a_light_rail_says_so():
    text = source([(1, "node", "A"), (2, "metanode", "⸋ $heading")])
    assert "light" in at(text, 2, 0).contents


def test_hovering_a_marker_names_the_kind_of_line():
    text = source([(1, "node", "A")])
    assert "Content node" in at(text, 1, 2).contents


def test_hovering_a_blank_marker_explains_why_it_is_not_a_content_marker():
    text = source([(1, "node", "A")]) + "\n┋┋\u2003┅"
    assert "Blank node" in at(text, 2, 3).contents


def test_hovering_a_sigil_names_its_form():
    text = source([(1, "node", "A"), (2, "metanode", "⸆ prose")])
    assert "Description" in at(text, 2, text.split("\n")[2].index("⸆")).contents


def test_hovering_a_known_keyword_explains_it():
    text = source([(1, "node", "A"), (2, "metanode", "⸋ $heading")])
    body = at(text, 2, text.split("\n")[2].index("$heading")).contents
    assert "$heading" in body and "heading" in body


def test_hovering_an_unknown_keyword_lists_the_vocabulary():
    """The vocabulary is closed and short, so showing it beats guessing."""
    text = source([(1, "node", "A"), (2, "metanode", "⸋ $nonsense")])
    body = at(text, 2, text.split("\n")[2].index("$nonsense")).contents
    assert "not a known keyword" in body
    assert "$heading" in body


def test_hovering_a_delimiter_covers_the_whole_span():
    text = source([(1, "node", "A ⸢bold⸣ end")])
    raw = text.split("\n")[1]
    found = at(text, 1, raw.index("⸢"))
    assert "Bold" in found.contents
    encoded = raw.encode("utf-16-le")
    covered = encoded[found.range.start.character * 2:found.range.end.character * 2]
    assert covered.decode("utf-16-le") == "⸢bold⸣"


def test_hovering_the_closing_delimiter_covers_the_same_span():
    text = source([(1, "node", "A ⸢bold⸣ end")])
    raw = text.split("\n")[1]
    assert at(text, 1, raw.index("⸣")).range == at(text, 1, raw.index("⸢")).range


def test_an_unpaired_delimiter_and_an_escaped_one_are_told_apart():
    text = source([(1, "node", "⸤lone and ␛⸢escaped")])
    raw = text.split("\n")[1]
    assert "Unpaired" in at(text, 1, raw.index("⸤")).contents
    assert "Escaped" in at(text, 1, raw.index("⸢")).contents


def test_hovering_an_escape_explains_the_run_rule():
    text = source([(1, "node", "a ␛⸢ b")])
    body = at(text, 1, text.split("\n")[1].index("␛")).contents
    assert "Escape" in body


def test_hovering_ordinary_text_says_nothing():
    text = source([(1, "node", "just words")])
    assert at(text, 1, text.split("\n")[1].index("just")) is None


def test_hovering_past_the_end_of_a_line_is_not_an_error():
    text = source([(1, "node", "short")])
    assert f.hover(text, 1, 999) is None
    assert f.hover(text, 999, 0) is None
