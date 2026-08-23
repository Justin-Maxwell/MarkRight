"""The assistive editing layer, tested by asking what a document becomes.

Assertions here run an edit and compare the resulting source, rather than
checking a list of ranges. A range that is off by one is not wrong in an
interesting way — it is wrong because the document ends up malformed, and saying
so directly is what makes these tests readable when one fails.

Where a fix claims to answer a finding, the test re-lints afterwards. That is
the property that matters and the one most easily lost: a quick fix that leaves
the diagnostic standing is worse than none, because it looks like it worked.
"""

import pytest

import lsp_edits as e
from examples import build
from lint import lint

HEADER = build([])
TREE = [(1, "node", "Top"), (2, "node", "Child")]


def source(rows) -> str:
    return build(rows)


def last(text: str) -> str:
    return text.split("\n")[-1]


# --- building a line ---------------------------------------------------------


def test_a_built_line_is_the_line_a_round_trip_emits():
    """Otherwise every assisted edit would show as a diff the moment the
    document was normalised."""
    from markright import emit, parse
    for rows in ([(1, "node", "One")], TREE, [(1, "node", "A"), (2, "metanode", "⸋ $heading")]):
        text = source(rows)
        assert e.apply(text, e.canonicalise(text)) == text
        assert emit(parse(text)) == text


def test_a_blank_line_stops_at_the_marker():
    """A trailing EN after ┅ would be invisible whitespace, and emit writes none."""
    assert e.build_line(1, "node", "", blank=True) == "┋ ┅"


def test_a_line_reads_back_to_what_built_it():
    for depth in (1, 2, 5):
        for kind in ("node", "metanode", "soft"):
            assert e.read_line(e.build_line(depth, kind, "x")) == (depth, kind, "x")


def test_a_line_that_is_not_markright_reads_as_nothing():
    assert e.read_line("plain prose") is None
    assert e.read_line("") is None


def test_reading_tolerates_a_non_canonical_separator():
    """The assistance is for documents part-way to being right."""
    assert e.read_line("┋ ━ ascii") == (1, "node", "ascii")


# --- pressing Enter ----------------------------------------------------------


def test_enter_after_a_text_line_opens_the_next_at_the_same_depth():
    text = source(TREE) + "\n"
    after = e.apply(text, e.continue_line(text, len(text.split("\n"))))
    assert last(after) == e.build_line(2, "node")


def test_enter_on_an_empty_node_steps_out_instead_of_repeating_it():
    """As pressing Enter on an empty bullet leaves a list. Without it there is no
    way out of a subtree but deleting rail glyphs one at a time."""
    text = source(TREE) + "\n" + e.build_line(2, "node") + "\n"
    after = e.apply(text, e.continue_line(text, len(text.split("\n"))))
    assert last(after) == e.build_line(1, "node")


def test_stepping_out_of_depth_one_clears_the_line_rather_than_reaching_depth_zero():
    text = source([(1, "node", "Top")]) + "\n" + e.build_line(1, "node") + "\n"
    after = e.apply(text, e.continue_line(text, len(text.split("\n"))))
    assert last(after) == ""


def test_enter_leaves_a_line_that_already_has_text_alone():
    """Enter mid-sentence is a split, not a new node. Guessing would eat text."""
    text = source(TREE)
    assert e.continue_line(text, 2) == []


def test_what_follows_a_continuation_is_a_sibling_not_another_continuation():
    text = source([(1, "node", "Top")]) + "\n" + e.build_line(1, "soft", "more") + "\n"
    after = e.apply(text, e.continue_line(text, len(text.split("\n"))))
    assert last(after) == e.build_line(1, "node")


# --- depth -------------------------------------------------------------------


def test_indenting_adds_a_rail_glyph():
    text = source(TREE)
    assert last(e.apply(text, e.reindent(text, 3, 3, 1))) == e.build_line(3, "node", "Child")


def test_a_run_shifts_together_so_a_subtree_keeps_its_shape():
    text = source(TREE)
    after = e.apply(text, e.reindent(text, 2, 3, 1)).split("\n")
    assert after[1:] == [e.build_line(2, "node", "Top"), e.build_line(3, "node", "Child")]


def test_a_run_that_would_reach_depth_zero_does_not_move_at_all():
    """Silently flattening part of a selection is worse than refusing it."""
    text = source(TREE)
    assert e.reindent(text, 2, 3, -1) == []


def test_outdenting_a_deep_run_is_allowed():
    text = source(TREE)
    assert e.reindent(text, 3, 3, -1) != []


def test_a_blank_node_keeps_its_marker_when_it_moves():
    text = source([(1, "node", "Top")]) + "\n" + e.build_line(2, "node", "", True)
    assert last(e.apply(text, e.reindent(text, 3, 3, 1))) == e.build_line(3, "node", "", True)


# --- wrapping ----------------------------------------------------------------

LONG = "the quick brown fox jumps over the lazy dog and then keeps going onward"


def test_wrapping_folds_onto_soft_continuations():
    """╰ is what the format already has for convenience wrapping, so the editor
    never has to fake a hanging indent — the document says where the line broke."""
    text = source([(1, "node", LONG)])
    folded = e.apply(text, e.wrap(text, 40)).split("\n")
    assert len(folded) > 2
    assert e.read_line(folded[2])[1] == "soft"
    assert all(len(line) <= 40 for line in folded[1:])


def test_a_continuation_rides_the_light_rail():
    """Whatever it continues — it is not itself content."""
    text = source([(1, "node", LONG)])
    folded = e.apply(text, e.wrap(text, 40)).split("\n")
    assert folded[2].startswith("┊")


def test_unwrapping_restores_exactly_what_was_wrapped():
    text = source([(1, "node", LONG)])
    folded = e.apply(text, e.wrap(text, 40))
    assert e.apply(folded, e.unwrap(folded)) == text


def test_rewrapping_depends_on_the_width_asked_for_not_the_one_before():
    """Folding an already-folded line would keep every break the old width made."""
    text = source([(1, "node", LONG)])
    narrow = e.apply(text, e.rewrap(text, 30))
    wide = e.apply(narrow, e.rewrap(narrow, 70))
    assert wide == e.apply(text, e.rewrap(text, 70))


def test_a_word_longer_than_the_room_is_left_whole():
    """Breaking inside one would change what the document says — a URL or a chip
    is not something a wrap may cut."""
    assert e.fold("short https://example.com/a/very/long/path", 12) == [
        "short", "https://example.com/a/very/long/path"]


def test_a_line_that_already_fits_is_not_touched():
    text = source(TREE)
    assert e.wrap(text, 100) == []


def test_a_hard_break_is_not_joined_back():
    """It is content, not convenience."""
    text = source([(1, "node", "Top")]) + "\n" + e.build_line(1, "hard", "kept apart")
    assert e.apply(text, e.unwrap(text)) == text


# --- surrounding -------------------------------------------------------------


def test_surrounding_adds_the_pair():
    assert e.surround("bold", "bold") == "⸢bold⸣"


def test_surrounding_twice_takes_it_back_off():
    """Pressing Ctrl-B twice means undo, not nesting."""
    assert e.surround(e.surround("x", "italic"), "italic") == "x"


@pytest.mark.parametrize("kind", sorted(e.DELIMITERS))
def test_every_inline_kind_can_be_surrounded(kind):
    assert e.surround("x", kind) != "x"
    assert e.surround(e.surround("x", kind), kind) == "x"


# --- quick fixes -------------------------------------------------------------

BROKEN = {
    "MR001": "┋ ━ Orphan",
    "MR003": HEADER + "\nplain line",
    "MR006": HEADER + "\n┋ ━ ascii separators",
    "MR007": HEADER + "\n┊ ━ light rail, heavy marker",
    "MR008": HEADER + "\n┋ ━ ",
    "MR021": HEADER + "\n┋ ┅ text on a blank",
    "MR025": HEADER + "\n┋ ━text jammed against the marker",
}


@pytest.mark.parametrize("code", sorted(BROKEN))
def test_a_fix_clears_the_finding_it_answers(code):
    """The property most easily lost. A quick fix that leaves its diagnostic
    standing is worse than none — it looks like it worked."""
    text = BROKEN[code]
    line = len(text.split("\n"))
    found = [f for f in e.fixes(text, line) if f.code == code]
    assert found, f"{code} was offered no fix"
    # A code can fire more than once on a line — MR006 once per separator — and
    # each fix answers its own occurrence, so all of them have to be applied
    # before the code is gone.
    after = e.apply(text, [edit for fix in found for edit in fix.edits])
    assert code not in [f.code for f in lint(after)]


def test_a_fix_introduces_no_new_finding():
    for code, text in BROKEN.items():
        line = len(text.split("\n"))
        for fix in [f for f in e.fixes(text, line) if f.code == code]:
            before = {f.code for f in lint(text)}
            after = {f.code for f in lint(e.apply(text, list(fix.edits)))}
            assert not after - before, (code, after - before)


def test_an_unknown_keyword_is_offered_the_ones_it_nearly_spells():
    text = source([(1, "node", "W"), (2, "metanode", "⸋ $headin")])
    titles = [f.title for f in e.fixes(text, 3) if f.code == "MR014"]
    assert "Change to $heading" in titles


def test_a_keyword_nothing_resembles_is_offered_nothing():
    """Better than proposing a keyword that shares two letters with it."""
    text = source([(1, "node", "W"), (2, "metanode", "⸋ $zzzzzzzz")])
    assert [f for f in e.fixes(text, 3) if f.code == "MR014"] == []


def test_a_link_with_no_expansion_is_offered_one():
    from markright import REF_SEP
    text = source([(1, "node", f"see ⸉here{REF_SEP}spec⸊")])
    [fix] = [f for f in e.fixes(text, 2) if f.code == "MR016"]
    after = e.apply(text, list(fix.edits))
    assert "⸈ spec" in after


def test_only_mechanical_findings_are_offered_fixes():
    """A quick fix that guesses gets accepted without being read."""
    assert "MR013" not in e.FIXABLE      # which sigil did you want
    assert "MR010" not in e.FIXABLE      # what depth did you mean
    assert "MR015" not in e.FIXABLE      # which delimiter is missing


# --- formatting --------------------------------------------------------------


def test_formatting_canonicalises_separators_and_rail_weight():
    text = HEADER + "\n┊ ━ wrong weight, ascii separators"
    assert last(e.apply(text, e.canonicalise(text))) == e.build_line(
        1, "node", "wrong weight, ascii separators")


def test_formatting_never_touches_the_text():
    """Which is what makes it safe on save. Formatting that could change what a
    document says is not formatting."""
    text = source([(1, "node", "  spaced  ⸢bold⸣  text  ")])
    after = e.apply(text, e.canonicalise(text))
    assert e.read_line(last(after))[2] == e.read_line(last(text))[2]


def test_formatting_leaves_a_document_that_is_already_canonical_alone():
    text = source(TREE)
    assert e.canonicalise(text) == []


def test_formatting_does_not_wrap():
    """Re-flowing prose is a change a writer should ask for, not one that
    happens while they save."""
    text = source([(1, "node", LONG)])
    assert e.canonicalise(text) == []


# --- completion --------------------------------------------------------------


def test_every_inline_pair_is_offered_and_inserts_both_halves():
    """An unpaired delimiter is valid MarkRight that renders as a literal, so a
    half-inserted pair would quietly become text rather than being reported."""
    offered = {c.label: c.insert for c in e.inline_completions()}
    for kind, opener, closer in __import__("markright").INLINE_PAIRS:
        insert = offered[kind]
        assert insert.startswith(opener) and insert.endswith(closer)
        assert "$0" in insert


def test_the_sigils_are_offered_by_the_name_the_spec_gives_them():
    labels = {c.label for c in e.sigil_completions()}
    assert {"description", "comment", "internal", "external", "expansion"} <= labels


def test_keywords_are_offered_inside_a_metanode():
    text = source([(1, "node", "A"), (2, "metanode", "⸋ $")])
    labels = {c.label for c in e.completions(text, 3, len(text.split("\n")[2]))}
    assert "heading" in labels and "blockcode" in labels


def test_keywords_are_not_offered_in_prose():
    """The vocabulary applies inside an internal attribute; elsewhere it is noise."""
    text = source([(1, "node", "costs $5")])
    labels = {c.label for c in e.completions(text, 2, len(text.split("\n")[1]))}
    assert "heading" not in labels


def test_completion_labels_are_reachable_from_a_keyboard():
    """Completion is the input method here, not a shortcut — everything the
    language is made of is off the keyboard."""
    for item in e.inline_completions() + e.sigil_completions() + e.keyword_completions():
        assert item.label.isascii(), item.label


# --- composing ---------------------------------------------------------------


def test_a_reference_arrives_with_the_expansion_it_needs():
    """A link without one is MR016, an error the writer would be told about a
    moment later."""
    text = source(TREE)
    raw = text.split("\n")[1]
    start = raw.index("Top") + 1
    after = e.apply(text, e.add_reference(text, 2, start, start + 3))
    assert "MR016" not in [f.code for f in lint(after)]


def test_a_code_block_is_declared_the_way_every_other_directive_is():
    """A metanode on a child, not a syntax of its own."""
    text = source(TREE)
    after = e.apply(text, e.add_code_block(text, 2)).split("\n")
    assert e.read_line(after[2]) == (2, "metanode", "⸋ $blockcode")
    assert not [f for f in lint("\n".join(after)) if f.severity == "error"]
