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


def test_the_committed_file_is_what_the_generator_produces():
    """The committed markright.XCompose is the artefact people use — a compose
    file is a format in its own right, and shipping only a program that prints
    one would make every reader run it first.

    Committing it costs nothing in truth-sources because of this test. Checking
    is what prevents drift, not generating: the hand-written block that came
    before drifted because nothing compared it to anything.
    """
    from pathlib import Path
    committed = Path(__file__).with_name("markright.XCompose").read_text(encoding="utf-8")
    assert committed == compose.block(), (
        "markright.XCompose is stale; regenerate with: python3 compose.py > markright.XCompose"
    )


def test_the_committed_file_says_how_to_use_it():
    from pathlib import Path
    text = Path(__file__).with_name("markright.XCompose").read_text(encoding="utf-8")
    assert "include" in text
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


# --- the break keys ---------------------------------------------------------


def test_the_break_keys_keep_their_names():
    """LINE-BREAK and PARAGRAPH, from the hand-written block. A hard break is a
    paragraph break, so `p` is the hard one."""
    keys = {kind: key for key, kind, _, _ in compose.LINE_KEYS}
    assert keys["soft"] == "l"
    assert keys["hard"] == "p"


def test_the_break_labels_describe_meaning_not_a_target():
    """MarkRight is semantic. How a break reaches Markdown is the transpiler's
    business and may differ per target, so a label naming one target's output
    would go stale the moment that mapping changed."""
    labels = " ".join(label for _, kind, _, label in compose.LINE_KEYS
                      if kind in ("soft", "hard"))
    for leaked in ("<br", "markdown", "html", "backslash"):
        assert leaked not in labels.lower(), leaked
