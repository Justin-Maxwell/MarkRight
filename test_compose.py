"""The compose block, tested by parsing back what it would type.

A compose file has no other check available. Nothing at the keyboard tells you a
sequence emits the wrong glyph, or that a shorter sequence has shadowed a longer
one so it can never fire — you find out by typing it and reading the result. So
the tests here type it: each line-prefix binding is run through the parser and
the linter, and the question asked is whether the document it opens is the one
the comment beside it claims.

That is also the reason the block is generated. The hand-written one it replaces
had inline pairs that were still exactly right and line markers two schemes out
of date, and nothing announced the difference.
"""

import pytest

import compose
import markright as m
from lint import lint
from lsp_edits import read_line


def emitted() -> dict[str, tuple[str, str]]:
    """Sequence to (emitted text, comment)."""
    return {sequence: (text, comment)
            for _, sequence, text, comment in compose.rules()}


# --- the failure a compose file invites --------------------------------------


def test_no_sequence_shadows_another():
    """A sequence that is a proper prefix of another completes first, and the
    longer one can never be reached. Nothing about typing it looks wrong."""
    assert compose.conflicts(compose.rules()) == []


def test_the_shadow_check_catches_one():
    """The check has to be known to work, since nothing else would notice."""
    planted = [
        ("s", "<Multi_key> <a>", "x", "short"),
        ("s", "<Multi_key> <a> <b>", "y", "long"),
    ]
    assert compose.conflicts(planted) == ["<Multi_key> <a> shadows <Multi_key> <a> <b>"]


def test_the_shadow_check_catches_a_duplicate():
    planted = [("s", "<Multi_key> <a>", "x", "one"),
               ("s", "<Multi_key> <a>", "y", "two")]
    assert compose.conflicts(planted) == ["duplicate sequence: <Multi_key> <a>"]


def test_building_the_block_refuses_a_conflict(monkeypatch):
    monkeypatch.setattr(compose, "DEPTHS", (1, 1))      # every rule twice
    with pytest.raises(ValueError, match="conflicting"):
        compose.block()


# --- the pairs ---------------------------------------------------------------


def test_every_inline_pair_has_a_binding():
    keys = set(compose.PAIR_KEYS)
    assert keys == {kind for kind, _, _ in m.INLINE_PAIRS}


def test_a_pair_emits_both_halves():
    """Typing only the opener would leave valid MarkRight that renders as a
    literal — wrong in a way nothing reports."""
    found = emitted()
    for kind, opener, closer in m.INLINE_PAIRS:
        sequence = compose.sequence(compose.PAIR_LEAD + (compose.PAIR_KEYS[kind],))
        text, _ = found[sequence]
        assert text.startswith(opener) and text.endswith(closer), kind


def test_a_two_part_construct_brings_its_separator():
    found = emitted()
    chip = compose.sequence(compose.PAIR_LEAD + (compose.PAIR_KEYS["chip"],))
    link = compose.sequence(compose.PAIR_LEAD + (compose.PAIR_KEYS["link"],))
    assert found[chip][0] == "⸦" + m.CHIP_SEP + "⸧"
    assert found[link][0] == "⸉" + m.REF_SEP + "⸊"


# --- the line prefixes -------------------------------------------------------


@pytest.mark.parametrize("depth,key,kind,sigil,label", compose.line_rules())
def test_a_line_prefix_opens_the_line_it_claims_to(depth, key, kind, sigil, label):
    """Parsed back, not compared as a string — the question is what the document
    becomes, which is what a string comparison would only be a proxy for."""
    prefix = compose.line_prefix(depth, kind, sigil, blank=(key == "b"))
    parsed = read_line(prefix + ("" if key == "b" else "text"))
    assert parsed is not None, prefix
    assert parsed[0] == depth
    assert parsed[1] == kind
    assert parsed[2].startswith(sigil)


@pytest.mark.parametrize("depth,key,kind,sigil,label", compose.line_rules())
def test_a_line_prefix_lints_clean(depth, key, kind, sigil, label):
    """The whole point of regenerating. The block this replaces emitted only the
    EN separator and called the rule optional, which the linter now reports as
    MR025 — an error, not a style note."""
    header = m.SOH + "MarkRight" + m.US + m.VERSION + m.US + "boxdraw" + m.US + m.CR
    body = "\n".join(
        compose.line_prefix(level, "node") + f"level {level}"
        for level in range(1, depth)
    )
    prefix = compose.line_prefix(depth, kind, sigil, blank=(key == "b"))
    line = prefix + ("" if key == "b" else (sigil and "$heading" or "text"))
    document = "\n".join(part for part in (header, body, line) if part)
    assert [f.code for f in lint(document) if f.severity == "error"] == []


def test_both_mandatory_separators_are_emitted():
    """EM after the rail run, EN after the marker. Neither is optional, and the
    hand-written block carried only the second."""
    prefix = compose.line_prefix(2, "node")
    assert prefix == m.RAIL_CONTENT * 2 + m.EM + m.MARK_NODE + m.EN


def test_a_blank_node_stops_at_the_marker():
    """There is no text for an EN to separate, and a trailing one would be
    invisible whitespace."""
    assert compose.line_prefix(1, "node", blank=True) == (
        m.RAIL_CONTENT + m.EM + m.MARK_BLANK)


def test_the_rail_weight_follows_the_marker():
    """Heavy carries content, light carries everything else — so depth and line
    kind are no longer independent, and a bare indent unit cannot exist."""
    assert compose.line_prefix(3, "node").startswith(m.RAIL_CONTENT * 3)
    for kind in ("metanode", "soft", "hard"):
        assert compose.line_prefix(3, kind).startswith(m.RAIL_OTHER * 3)


def test_every_metadata_sigil_is_reachable():
    """The taxonomy was left unbound entirely by the hand-written block, which is
    what its own session log recorded as the singletons still needing a scheme."""
    bound = {sigil for _, _, sigil, _ in compose.LINE_KEYS if sigil}
    assert bound == set(m.META_FORMS)


def test_every_line_kind_is_reachable():
    kinds = {kind for _, kind, _, _ in compose.LINE_KEYS}
    assert kinds == {"node", "metanode", "soft", "hard"}


# --- coverage ----------------------------------------------------------------


def test_every_glyph_the_format_uses_can_be_typed():
    """The property that makes this generated rather than written. A glyph added
    to markright.py and not reachable here is a glyph with no input method."""
    needed = (set(m.OPENERS) | set(m.CLOSERS) | set(m.META_FORMS) | {
        m.RAIL_CONTENT, m.RAIL_OTHER, m.MARK_NODE, m.MARK_BLANK, m.MARK_META,
        m.MARK_SOFT, m.MARK_HARD, m.ESCAPE, m.CHIP_SEP, m.REF_SEP,
        m.EM, m.EN, m.SOH, m.US, m.CR})
    typeable = set("".join(text for _, _, text, _ in compose.rules()))
    assert not needed - typeable, sorted(needed - typeable)


def test_the_version_header_can_be_typed_whole():
    """It is exact, unguessable and needed once per document — the strongest case
    in the format for a single binding."""
    found = emitted()
    header = found[compose.sequence(compose.LINE_LEAD + ("v",))][0]
    assert m.parse_header(header) is not None
    assert m.parse_header(header).version == m.VERSION


def test_the_block_says_it_is_generated():
    text = compose.block()
    assert "compose.py" in text and "Do not edit by hand" in text


def test_the_block_is_stable():
    assert compose.block() == compose.block()


def test_every_rule_reaches_the_block():
    text = compose.block()
    for _, sequence, _, _ in compose.rules():
        assert sequence in text


def test_no_binding_exists_for_a_metanode_at_depth_one():
    """It would annotate nothing — there is no line above it to be metadata
    about — and the linter reports MR011, an error. A key that can only ever
    produce a wrong line is a way to be wrong faster."""
    for _, sequence, text, _ in compose.rules():
        if text.startswith(m.RAIL_OTHER + m.EM + m.MARK_META):
            pytest.fail(f"{sequence} opens a depth-1 metanode")


def test_a_metanode_is_reachable_from_depth_two():
    """Which is the shallowest depth one can exist at."""
    shallowest = [text for _, _, text, _ in compose.rules()
                  if text.startswith(m.RAIL_OTHER * 2 + m.EM + m.MARK_META)]
    assert len(shallowest) == len([k for k in compose.LINE_KEYS if k[1] == "metanode"])


# --- what the break keys claim -----------------------------------------------


def test_the_break_keys_are_named_for_the_terms_the_format_uses():
    """The hand-written block's `l` and `p` were mnemonic for LINE-BREAK and
    PARAGRAPH continuation, names the format stopped using when the rail scheme
    landed. The paragraph one is the hard break."""
    keys = {kind: key for key, kind, _, _ in compose.LINE_KEYS}
    assert keys["soft"] == "s"
    assert keys["hard"] == "h"


def test_neither_break_starts_a_new_block():
    """Which is what the labels beside them claim, and the claim worth pinning:
    a paragraph boundary inside one node's content has no spelling, so a comment
    promising one would be describing a feature that does not exist."""
    import html5lib

    from renderers import RENDERERS
    from to_markdown import transpile as mr_to_md

    document = "\n".join([
        m.SOH + "MarkRight" + m.US + m.VERSION + m.US + "boxdraw" + m.US + m.CR,
        compose.line_prefix(1, "node") + "first",
        compose.line_prefix(1, "soft") + "joined by a space",
        compose.line_prefix(1, "hard") + "on its own line",
    ])
    markdown, _ = mr_to_md(document)
    html = RENDERERS["markdown-it-py"](markdown)
    parsed = html5lib.parse(html, namespaceHTMLElements=False)
    assert len(parsed.find("body").findall(".//p")) == 1
    assert parsed.find("body").findall(".//br")


def test_a_soft_break_is_rejoined_as_a_space():
    from to_markdown import transpile as mr_to_md
    document = "\n".join([
        m.SOH + "MarkRight" + m.US + m.VERSION + m.US + "boxdraw" + m.US + m.CR,
        compose.line_prefix(1, "node") + "first",
        compose.line_prefix(1, "soft") + "second",
    ])
    markdown, _ = mr_to_md(document)
    assert markdown.endswith("first\nsecond")      # a bare newline, which reflows
