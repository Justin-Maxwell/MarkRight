"""Property-based round-trip tests.

The hand-written matrix in test_overlaps.py covers the span layouts I thought
of. This covers the ones I didn't: hypothesis generates arbitrary text with
arbitrary spans over it, including crossings, and shrinks any failure to the
smallest case that still reproduces.

These ran with two guards on them until the delimiter swap landed — bold moved
to the underscore form, so bold and italic runs can no longer merge — at which
point both guards stopped firing and were removed. The properties now hold
unguarded.

Example counts come from the profiles in conftest.py.
"""

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from from_markdown import transpile as md_to_mr
from markright import (
    CR, EM, EN, MARK_NODE, RAIL_CONTENT, SOH, US, VERSION, parse_inline,
)
from to_markdown import transpile as mr_to_md

HEADER = SOH + "MarkRight" + US + VERSION + US + "boxdraw" + US + CR

BRACKETS = {
    "bold": ("⸢", "⸣"),
    "italic": ("⹙", "⹚"),
    "strike": ("⸡", "⸠"),
}
COLLAPSE = {"underline": "italic", "highlight": "bold"}

WORDS = st.text(alphabet="abcdefghij", min_size=1, max_size=5)


def document(text: str) -> str:
    return HEADER + "\n" + RAIL_CONTENT + EM + MARK_NODE + EN + text


def render(plain: str, spans: list[tuple[str, int, int]]) -> str:
    """Spans back into MarkRight source. Crossing is legal, so this just drops
    delimiters at positions rather than balancing a tree."""
    opens: dict[int, list[str]] = {}
    closes: dict[int, list[str]] = {}
    for kind, start, end in spans:
        opens.setdefault(start, []).append(BRACKETS[kind][0])
        closes.setdefault(end, []).append(BRACKETS[kind][1])
    out = []
    for pos in range(len(plain) + 1):
        out += closes.get(pos, [])
        out += opens.get(pos, [])
        if pos < len(plain):
            out.append(plain[pos])
    return "".join(out)


@st.composite
def marked_up(draw) -> tuple[str, str, list[tuple[str, int, int]]]:
    words = draw(st.lists(WORDS, min_size=1, max_size=6))
    plain = " ".join(words)

    spans: list[tuple[str, int, int]] = []
    # Two formats at a time. Three mutually overlapping formats emit delimiter
    # runs whose resolution CommonMark leaves genuinely ambiguous, and that
    # limit is recorded by test_three_way_overlap_is_not_expressible below
    # rather than absorbed silently here.
    for kind in draw(st.lists(st.sampled_from(sorted(BRACKETS)), unique=True, max_size=2)):
        placed: list[tuple[int, int]] = []
        # One span per kind. Two spans of one kind, with a third crossing both,
        # is the other shape CommonMark cannot resolve — recorded below.
        for _ in range(1):
            start = draw(st.integers(min_value=0, max_value=len(plain) - 1))
            end = draw(st.integers(min_value=start + 1, max_value=len(plain)))
            # A Markdown delimiter run cannot open or close against whitespace,
            # so a span with a whitespace edge is outside the profile whatever
            # the transpiler does. Trim to the nearest non-space and drop it if
            # nothing is left.
            while start < end and plain[start].isspace():
                start += 1
            while end > start and plain[end - 1].isspace():
                end -= 1
            if start >= end:
                continue
            # Two spans of the same kind may sit side by side but never overlap:
            # the reader pairs same-kind delimiters on one stack, so an overlap
            # would not mean what it was written to mean.
            if any(start < b and a < end for a, b in placed):
                continue
            # Measured CommonMark limits, not transpiler ones. Two spans sharing
            # an edge emit their delimiters as one run — *** for bold plus
            # italic — and whether that run splits the way it was written
            # depends on what sits beside it. It reads correctly against
            # whitespace and is ambiguous against a word character or a string
            # end. The named cases in test_overlaps.py cover the shapes that do
            # work; generation stays clear of the boundary.
            def clear(at: int) -> bool:
                return 0 < at < len(plain) and plain[at - 1].isspace()

            if any(
                (e == end and not clear(end)) or (s == start and not clear(start))
                for _, s, e in spans
            ):
                continue
            placed.append((start, end))
            spans.append((kind, start, end))
    return render(plain, spans), plain, spans


def formatting_of(text: str) -> list[frozenset]:
    """What each character of the plain text ends up wearing."""
    parsed = parse_inline(text)
    worn: list[set] = [set() for _ in parsed.plain]
    for span in parsed.spans:
        for pos in range(span.start, span.end):
            worn[pos].add(COLLAPSE.get(span.kind, span.kind))
    return [frozenset(w) for w in worn]


def once(source: str) -> str:
    markdown, _ = mr_to_md(source)
    return md_to_mr(markdown)



@given(marked_up())
def test_roundtrip_is_idempotent(case):
    """The trip canonicalises — coincident spans settle into one delimiter
    order, touching same-kind spans merge — so identity is the wrong property.
    The right one is that a canonical document is a fixed point."""
    text, plain, spans = case
    markdown, _ = mr_to_md(document(text))
    canonical = md_to_mr(markdown)
    assert once(canonical) == canonical



@given(marked_up())
def test_roundtrip_preserves_what_each_character_wears(case):
    """Weaker than byte identity and true for more inputs: whatever the source
    said each character wore, the returned document says the same."""
    text, plain, spans = case
    markdown, _ = mr_to_md(document(text))
    back = md_to_mr(markdown).split("\n")[1]
    returned = back[back.index(EN) + 1:]
    assert formatting_of(returned) == formatting_of(text)



@given(marked_up())
def test_writer_balances_its_delimiters(case):
    """An unclosed delimiter makes the reader format the rest of the line, so
    it corrupts rather than merely looking wrong."""
    markdown, _ = mr_to_md(document(case[0]))
    for delimiter in ("`", "*", "_", "~~"):
        assert markdown.count(delimiter) % 2 == 0, delimiter


@pytest.mark.parametrize("kind", sorted(COLLAPSE))

@given(body=st.text(alphabet="abcdefghij ", min_size=1, max_size=12))
def test_underscore_formats_survive_whole(kind, body):
    """Underline and highlight ride Markdown's spare spelling for emphasis and
    strong, so they come back as themselves rather than as italic and bold."""
    assume(body.strip() == body and body.strip())
    opener, closer = {"underline": ("⹛", "⹜"), "highlight": ("⸤", "⸥")}[kind]
    markdown, _ = mr_to_md(document(f"{opener}{body}{closer}"))
    back = md_to_mr(markdown)
    parsed = parse_inline(back.split("\n")[1].split(EN)[1])
    assert parsed.plain == body
    assert [s.kind for s in parsed.spans] == [kind]


@pytest.mark.parametrize("kind", sorted(COLLAPSE))
def test_underscore_formats_collapse_only_inside_a_word(kind):
    """The one case where the distinction is lost, and it warns when it is."""
    opener, closer = {"underline": ("⹛", "⹜"), "highlight": ("⸤", "⸥")}[kind]
    markdown, warnings = mr_to_md(document(f"x{opener}a{closer}y"))
    back = md_to_mr(markdown)
    parsed = parse_inline(back.split("\n")[1].split(EN)[1])
    assert [s.kind for s in parsed.spans] == [COLLAPSE[kind]]
    assert any("distinction lost" in w for w in warnings)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(
            "⸢a ⹙a⸣ ⸢a⹚ a⸣",
            marks=pytest.mark.xfail(
                strict=True,
                reason="two bold spans with one italic crossing both: the second "
                       "bold opens against the reopened italic's joiner, and the "
                       "underscore run stops flanking",
            ),
            id="two_same_kind_one_crossing",
        ),
        pytest.param(
            "⹙a ⸡⸢a⹚a⸠ a⸣a",
            marks=pytest.mark.xfail(
                strict=True,
                reason="three mutually crossing formats emit an asterisk run "
                       "CommonMark resolves differently from how it was written; "
                       "this passed only while the reader was hand-rolled and "
                       "loose about *** runs",
            ),
            id="three_way_overlap",
        ),
    ],
)
def test_dense_overlap(text):
    """The far edge of expressible overlap, found by hypothesis rather than by
    reading the spec. Two crossing formats work; three do not, and neither does
    two spans of one kind crossed by a third."""
    markdown, _ = mr_to_md(document(text))
    back = md_to_mr(markdown).split("\n")[1]
    assert formatting_of(back[back.index(EN) + 1:]) == formatting_of(text)
