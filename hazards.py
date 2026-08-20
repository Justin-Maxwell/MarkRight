"""Which characters of MarkRight text would be read as Markdown markup.

MarkRight spells its own formatting with brackets, so `*` `_` `` ` `` `[` and
the rest are ordinary text in a MarkRight document — and ordinary text that
Markdown will happily read as emphasis, a code span or a bullet. The writer
escapes what this module names; the linter warns about it. One implementation,
so the two can never disagree.

Two mechanisms, and conflating them is what made the first three attempts at
this wrong:

  inline   emphasis and strike need a **pair** — a delimiter run that can open
           and a later one that can close. CommonMark's flanking rules decide
           which a run can do, and they are why a footnote asterisk is safe:
           it hugs the end of a word, so it is right-flanking only. It can
           close. Nothing opens. Two of them still cannot emphasise.

           A code span does not use flanking at all: two runs of equal length
           pair wherever they sit.

  block    position only — what a line is allowed to start with. Nothing to do
           with flanking, and every miss in the measured sweeps was an
           incomplete list of these rather than a failure of the inline test.

Measured against the real round trip over 20,000 random strings drawn from
`*_`[]()~#>-.! a1`: no text that breaks is reported safe. About a fifth of that
line noise is reported unsafe when it would in fact have survived, which costs
one needless backslash and nothing else. On prose the spurious rate is far
lower — `snake_case_name` is the one that shows up, because the intraword
restriction on underscore saves it and the flanking test does not model that.

Characters that reached MarkRight through the ␛ escape are exempt. That is the
author saying "pass this through as real Markdown", and it is what makes
`*this␛*` come back as italic: the escaped asterisk is invisible here, so the
bare one is a lone run, so nothing is escaped and both reach Markdown as `*`.
"""

PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")

# Punctuation, so a neighbouring run's flanking is judged the same way, but not
# a delimiter, so it cannot join a run or start a block.
EXEMPT_MASK = "!"

PAIRED = "*_~"          # emphasis and strike, by flanking
BULLETS = ("*", "-", "+")


def runs(text: str, glyph: str) -> list[tuple[int, int]]:
    """Every maximal run of one glyph, as (start, end)."""
    out, i = [], 0
    while i < len(text):
        if text[i] == glyph:
            j = i
            while j < len(text) and text[j] == glyph:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def flanking(text: str, start: int, end: int) -> tuple[bool, bool]:
    """CommonMark left- and right-flanking for one delimiter run.

    The ends of the string count as whitespace, which is what makes a trailing
    asterisk able to close but never open.
    """
    before = text[start - 1] if start else " "
    after = text[end] if end < len(text) else " "
    before_space, after_space = before.isspace(), after.isspace()
    before_punct, after_punct = before in PUNCTUATION, after in PUNCTUATION
    return (
        not after_space and (not after_punct or before_space or before_punct),
        not before_space and (not before_punct or after_space or after_punct),
    )


def opens_closes(text: str, start: int, end: int, glyph: str) -> tuple[bool, bool]:
    """What a run can actually do, which is not the same as how it flanks.

    Underscore carries an extra restriction the asterisk does not: a run that
    flanks on both sides can neither open nor close unless punctuation on the
    far side says otherwise. That is the rule that keeps `snake_case_name` out
    of the escaping — every underscore in it is intraword, so none can pair.
    `__init__` is not so lucky: its runs sit against spaces on the outside, so
    one opens and one closes, and it really does come back bold.
    """
    left, right = flanking(text, start, end)
    if glyph != "_":
        return left, right
    before = text[start - 1] if start else " "
    after = text[end] if end < len(text) else " "
    return (left and (not right or before in PUNCTUATION),
            right and (not left or after in PUNCTUATION))


def masked(text: str, exempt: frozenset[int]) -> str:
    if not exempt:
        return text
    return "".join(EXEMPT_MASK if i in exempt else ch for i, ch in enumerate(text))


def inline_positions(text: str) -> set[int]:
    """Positions whose character would take part in inline markup.

    Every character of every run of a glyph is returned once any pairing for
    that glyph exists, because any run can pair with any other — escaping one
    character of a run of two leaves a run of one, which still emphasises.
    """
    found: set[int] = set()

    for glyph in PAIRED:
        found_runs = runs(text, glyph)
        marks = [opens_closes(text, s, e, glyph) for s, e in found_runs]
        if any(opens and any(closes for _, closes in marks[i + 1:])
               for i, (opens, _) in enumerate(marks)):
            found.update(p for s, e in found_runs for p in range(s, e))

    # A code span pairs two runs of equal length, wherever they sit.
    tick_runs = runs(text, "`")
    lengths = [e - s for s, e in tick_runs]
    if any(length in lengths[i + 1:] for i, length in enumerate(lengths)):
        found.update(p for s, e in tick_runs for p in range(s, e))

    # A bracket pair is markup only when something follows it: `(` makes an
    # inline link, `[` a reference one. A bare pair is literal text — `a[0]`
    # and `[bracketed]` both render as themselves — so escaping every pair
    # would put backslashes through prose that never needed them. A shortcut
    # reference `[x]` does become a link when a matching definition exists,
    # but MarkRight writes every link inline and so emits no definitions.
    #
    # Both halves go, not just the opener: neutralising the inner bracket of
    # `[a[b](c)` would let the `]` pair with the outer one instead, which is a
    # link again. Escaping the `]` leaves nothing for either to close.
    opened: list[int] = []
    for pos, ch in enumerate(text):
        if ch == "[":
            opened.append(pos)
        elif ch == "]" and opened:
            start = opened.pop()
            if text[pos + 1:pos + 2] in ("(", "["):
                found.update((start, pos))

    return found


def block_positions(text: str) -> set[int]:
    """Positions that would make the line open a block rather than a paragraph.

    Escaping the first character of the marker is enough in every case: a
    bullet, a heading, a quote and a thematic break all stop being one, and an
    ordered list needs its `.` or `)` neutralised instead, since the digits are
    not the markup.
    """
    lead = len(text) - len(text.lstrip())
    body = text[lead:]
    if not body:
        return set()

    if body[0] in "#>" or body.startswith(("```", "~~~")):
        return {lead}

    for bullet in BULLETS:
        if body == bullet or body.startswith(bullet + " "):
            return {lead}

    digits = len(body) - len(body.lstrip("0123456789"))
    if digits and body[digits:digits + 1] in (".", ")"):
        rest = body[digits + 1:]
        if rest == "" or rest.startswith(" "):
            return {lead + digits}

    # A thematic break: three or more of one of * - _, spaces allowed between
    # them and nothing else on the line.
    bare = body.replace(" ", "").replace("\t", "")
    if len(bare) >= 3 and len(set(bare)) == 1 and bare[0] in "*-_":
        return {lead}

    return set()


def positions(text: str, exempt: frozenset[int] = frozenset(),
              at_line_start: bool = True) -> set[int]:
    """Every position in text that has to be neutralised, minus the exempt ones.

    at_line_start is False for text that will not begin its own block — a table
    cell, a heading's body — where the block rules cannot apply.
    """
    view = masked(text, exempt)
    found = inline_positions(view)
    if at_line_start:
        found |= block_positions(view)
    return found - exempt


def indented(text: str) -> bool:
    """Four leading spaces or a tab makes an indented code block, and no
    backslash prevents it — only changing the indentation does."""
    return text.startswith(("    ", "\t"))
