"""MarkRight structural reader and writer.

Covers markright-glyph-spec.md: the version header, the depth rail, the five
line markers, the separators, the line-prefix grammar, and the leading
characters of the metadata line taxonomy.

Node text is carried verbatim — inline bracket formats are not parsed yet.
The Markdown mapping is absent; nothing in it is settled.
"""

from dataclasses import dataclass, field

# --- glyphs, per markright-glyph-spec.md §1 ---------------------------------

RAIL_CONTENT = "┋"          # ┋ heavy quadruple dash — content
RAIL_OTHER = "┊"            # ┊ light quadruple dash — everything else

MARK_NODE = "━"             # ━
MARK_BLANK = "┅"            # ┅ content node whose emptiness is deliberate
MARK_META = "┄"             # ┄
MARK_SOFT = "╰"             # ╰ soft break, convenience wrapping
MARK_HARD = "└"             # └ hard break

# ┅ is a second spelling of the node marker, not a fifth kind. Emptiness is a
# property of a node's text rather than a role its line plays, and every reader
# that switches on kind wants a blank cell to still be a cell.
KIND_OF_MARKER = {
    MARK_NODE: "node",
    MARK_BLANK: "node",
    MARK_META: "metanode",
    MARK_SOFT: "soft",
    MARK_HARD: "hard",
}
# Written out rather than inverted from KIND_OF_MARKER: two markers share the
# "node" kind, and inverting would silently elect ┅ as the one to write.
MARKER_OF_KIND = {
    "node": MARK_NODE,
    "metanode": MARK_META,
    "soft": MARK_SOFT,
    "hard": MARK_HARD,
}

EM, EN = " ", " "

# Each position takes exactly one inline whitespace character, and it is
# mandatory — a marker jammed against the rail is malformed, not terse.
#
# Read lenient, write canonical. Nominally EM after the rail and EN after the
# marker; any Space_Separator is accepted, because a console collapses EM and
# EN to one width, so source authored there arrives with plain spaces.
#
# Space_Separator, the whole category: every character in it has a fixed
# advance, which is what a rail needs to stay a rail. Tab joins them on the way
# in only — it is a positioning control rather than a width, so it is read and
# normalised away rather than dropping the line it turns up on.
CANONICAL_SEPARATORS = frozenset(
    "     　"
    + "".join(chr(c) for c in range(0x2000, 0x200b))
)
SEPARATORS = CANONICAL_SEPARATORS | {"\t"}

SOH, US, CR = "␁", "␟", "␍"   # ␁ ␟ ␍

META_FORMS = {
    "⸈": "expansion",       # ⸈
    "⸋": "internal",        # ⸋
    "⸖": "external",        # ⸖
    "⸲": "comment",         # ⸲
    # A description is prose about the node, not a directive that changes how it
    # renders — which is what every internal attribute is. Its own leading
    # character restores the taxonomy's rule that one glyph classifies a line
    # with no vocabulary lookup. U+2E06 RAISED INTERPOLATION MARKER: an
    # interpolation is text inserted by someone other than the original author.
    "⸆": "description",     # ⸆
}


# --- model ------------------------------------------------------------------


INLINE_PAIRS = [
    ("bold", "⸢", "⸣"),
    ("italic", "⹙", "⹚"),
    ("underline", "⹛", "⹜"),
    ("highlight", "⸤", "⸥"),
    ("super", "⁽", "⁾"),
    ("sub", "₍", "₎"),
    ("strike", "⸡", "⸠"),        # open U+2E21, close U+2E20
    ("chip", "⸦", "⸧"),
    ("link", "⸉", "⸊"),
    ("spoiler", "⸌", "⸍"),
]
OPENERS = {o: k for k, o, _ in INLINE_PAIRS}
CLOSERS = {c: k for k, _, c in INLINE_PAIRS}

ESCAPE = "␛"
CHIP_SEP = "⸵"
REF_SEP = "⸈"


# ┅ arrived in 0.2. The addition is forward-only — every 0.1 document is a valid
# 0.2 one, and a 0.1 reader meeting ┅ fails loudly rather than misreading it —
# so this is a version bump, not the dialect change the header also guards.
VERSION = "0.2"


@dataclass
class Header:
    version: str = VERSION
    dialect: str = ""
    user_area: str = ""


@dataclass
class Node:
    depth: int
    kind: str                                     # "node" | "metanode"
    text: str
    form: str | None = None                       # set when text opens with a sigil
    line: int = 0
    # Written ┅ rather than ━: the text is empty because the author meant it,
    # not because something went missing. Only ever set on kind "node" — ┅ is
    # heavy, and the heavy rail carries content.
    blank: bool = False
    children: list["Node"] = field(default_factory=list)
    continuations: list[tuple[str, str, int]] = field(default_factory=list)


@dataclass
class Document:
    header: Header
    roots: list[Node] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source_lines: list[str] = field(default_factory=list)
    has_header: bool = True


@dataclass
class Span:
    kind: str
    start: int          # index into Text.plain, inclusive
    end: int            # index into Text.plain, exclusive


@dataclass
class Text:
    plain: str
    spans: list[Span] = field(default_factory=list)
    unpaired: list[str] = field(default_factory=list)   # left as literals
    # Positions in plain that arrived escaped. Resolving an escape puts the
    # bare character back, so without this a reader cannot tell ␛⸈ from ⸈ —
    # and a link whose display text contains one would be cut at the wrong
    # place.
    escaped: frozenset[int] = frozenset()


def scan(raw: str) -> tuple[list[str], list[bool], list[int]]:
    """Resolve escapes, keeping each surviving character's place in the source.

    Returns the characters, whether each one arrived escaped and so is a literal,
    and where each one came from in ``raw``. That third list is what lets a
    caller point back at the source — a highlighter colouring a delimiter has to
    know which character on screen it is, and resolving an escape has by then
    moved every later index.

    One strip per run, never one per pair. A run of N escapes leaves N-1 of them
    as data and protects the character after it, so ␛␛␛␛* reads as ␛␛␛* — not
    ␛␛* as pairwise counting would give. Counting linearly means writing N
    literal escapes takes N+1, rather than doubling.
    """
    chars: list[str] = []
    literal: list[bool] = []
    origin: list[int] = []
    i = 0
    while i < len(raw):
        if raw[i] == ESCAPE:
            run = i
            while run < len(raw) and raw[run] == ESCAPE:
                run += 1
            for kept in range(run - i - 1):
                chars.append(ESCAPE)
                literal.append(True)
                origin.append(i + kept)
            if run < len(raw):
                chars.append(raw[run])
                literal.append(True)
                origin.append(run)
                run += 1
            i = run
        else:
            chars.append(raw[i])
            literal.append(False)
            origin.append(i)
            i += 1
    return chars, literal, origin


def source_spans(raw: str) -> list[Span]:
    """The inline spans of a line, indexed into the line itself.

    ``parse_inline`` indexes its spans into ``Text.plain``, which is the right
    answer for a renderer and the wrong one for anything looking at the source:
    plain has the delimiters removed and the escapes resolved, so an offset into
    it is not an offset into what the author typed. A highlighter needs the
    latter, and no map between them survives ``parse_inline``.

    So the pairing is done once more over the same scan, and each span covers the
    whole construct — opening delimiter through closing delimiter inclusive —
    because those glyphs are part of what gets coloured.
    """
    chars, literal, origin = scan(raw)

    open_stacks: dict[str, list[int]] = {}
    spans: list[Span] = []
    for pos, ch in enumerate(chars):
        if literal[pos]:
            continue
        if ch in CLOSERS and open_stacks.get(CLOSERS[ch]):
            start = open_stacks[CLOSERS[ch]].pop()
            spans.append(Span(CLOSERS[ch], origin[start], origin[pos] + 1))
        elif ch in OPENERS:
            open_stacks.setdefault(OPENERS[ch], []).append(pos)

    spans.sort(key=lambda s: (s.start, -s.end))
    return spans


def parse_inline(raw: str) -> Text:
    """Node text to plain text plus spans.

    Spans are a flat list, never a tree: crossing and overlapping spans are
    valid MarkRight data, so ⸤a ⹙b⸥ c⹚ stays crossed rather than being
    silently nested. Resolving that is a renderer's problem.

    An unpaired bracket stays in the text as a literal, per the error-tolerant
    parsing rule — there is no such thing as a malformed line.
    """
    chars, literal, _ = scan(raw)

    open_stacks: dict[str, list[int]] = {}
    pairs, consumed = [], set()
    for pos, ch in enumerate(chars):
        if literal[pos]:
            continue
        if ch in CLOSERS and open_stacks.get(CLOSERS[ch]):
            start = open_stacks[CLOSERS[ch]].pop()
            pairs.append((CLOSERS[ch], start, pos))
            consumed.update((start, pos))
        elif ch in OPENERS:
            open_stacks.setdefault(OPENERS[ch], []).append(pos)

    remap, out, escaped = {}, [], set()
    for pos, ch in enumerate(chars):
        if pos in consumed:
            continue
        remap[pos] = len(out)
        if literal[pos]:
            escaped.add(len(out))
        out.append(ch)

    def at_or_after(pos: int) -> int:
        while pos < len(chars) and pos not in remap:
            pos += 1
        return remap.get(pos, len(out))

    spans = [Span(k, at_or_after(s + 1), at_or_after(e)) for k, s, e in pairs]
    spans.sort(key=lambda s: (s.start, -s.end))

    unpaired = [chars[p] for stack in open_stacks.values() for p in stack]
    unpaired += [
        ch
        for pos, ch in enumerate(chars)
        if ch in CLOSERS and not literal[pos] and pos not in consumed
    ]
    return Text("".join(out), spans, unpaired, frozenset(escaped))


# --- reading ----------------------------------------------------------------


def parse_header(line: str) -> Header | None:
    """Parse ␁MarkRight␟0.1␟(dialect)␟(user-area)␍, or return None."""
    if not line.startswith(SOH + "MarkRight" + US):
        return None
    body = line[len(SOH + "MarkRight" + US):].removesuffix(CR)
    parts = body.split(US)
    return Header(*(parts + ["", ""])[:3])


def prefix_length(line: str) -> int:
    """How much of a line is rail, separators and marker, before the text begins.

    The same scan as ``parse_line`` without its reporting, for the callers that
    want to point at a node's own words rather than at the rail carrying them —
    the linter placing a column, an editor placing an underline or a highlight.

    Zero where there is no well-formed prefix to skip, which is the honest answer
    for a line that is not MarkRight: a caller that guessed a length would put a
    column inside the text. Whether that line is a defect is the linter's
    business, not this function's.
    """
    i = 0
    while i < len(line) and line[i] in (RAIL_CONTENT, RAIL_OTHER):
        i += 1
    if i == 0:
        return 0
    if i < len(line) and line[i] in SEPARATORS:
        i += 1
    if i >= len(line) or line[i] not in KIND_OF_MARKER:
        return 0
    i += 1
    if i < len(line) and line[i] in SEPARATORS:
        i += 1
    return i


def parse_line(line: str, lineno: int, warnings: list) -> tuple[int, str, str, bool] | None:
    """One source line to (depth, kind, text, blank). None for an empty line."""
    if not line.strip():
        return None

    i = 0
    while i < len(line) and line[i] in (RAIL_CONTENT, RAIL_OTHER):
        i += 1
    if i == 0:
        warnings.append(f"line {lineno}: no rail glyph, skipped")
        return None

    rails, depth = line[:i], i
    if len(set(rails)) > 1:
        warnings.append(f"line {lineno}: mixed rail glyphs in one line")

    # Exactly one separator in each position, never a run. Consuming a run
    # would swallow leading whitespace in the node's own text, which is
    # significant — a line of a fenced code block carries its indentation.
    #
    # Mandatory, and its absence is said rather than tolerated in silence: the
    # line still parses, because there is no such thing as a malformed line,
    # but a marker jammed against the rail was not what anyone meant.
    spaced = i < len(line) and line[i] in SEPARATORS
    if spaced:
        i += 1
    if i >= len(line) or line[i] not in KIND_OF_MARKER:
        # Said only once a marker is confirmed, or every line of a document
        # that is not MarkRight at all would report a missing separator too.
        warnings.append(f"line {lineno}: no marker after the rail run, skipped")
        return None
    if not spaced:
        warnings.append(f"line {lineno}: no separator between the rail and the marker")

    marker = line[i]
    kind = KIND_OF_MARKER[marker]
    i += 1
    if i < len(line):
        if line[i] in SEPARATORS:
            i += 1
        else:
            # A marker ending the line needs no separator after it — that is a
            # blank node, which is written ┅ and nothing else. Text jammed
            # against the marker is a separator that was left out.
            warnings.append(f"line {lineno}: no separator between the marker and the text")

    heavy = rails[0] == RAIL_CONTENT
    if heavy != (kind == "node"):
        warnings.append(f"line {lineno}: rail weight and marker disagree")

    # A ┅ that carries text is a contradiction, and the text is the half that
    # cannot be guessed back — so it wins, and the claim of blankness is what
    # gets dropped. Reported, never rejected.
    text = line[i:]
    if marker == MARK_BLANK and text:
        warnings.append(f"line {lineno}: ┅ carries text, which is what ━ is for")
    return depth, kind, text, marker == MARK_BLANK and not text


def parse(source: str) -> Document:
    all_lines = source.split("\n")
    header = parse_header(all_lines[0]) if all_lines else None

    doc = Document(header or Header())
    doc.source_lines = all_lines
    doc.has_header = header is not None

    body = all_lines[1:] if header else all_lines
    base = 2 if header else 1

    stack: list[Node] = []
    for offset, raw in enumerate(body):
        lineno = offset + base
        parsed = parse_line(raw, lineno, doc.warnings)
        if parsed is None:
            continue
        depth, kind, text, blank = parsed

        if kind in ("soft", "hard"):
            # A continuation attaches to the preceding line at its own depth, so
            # it pops to that depth rather than past it.
            while stack and stack[-1].depth > depth:
                stack.pop()
            owner = stack[-1] if stack and stack[-1].depth == depth else None
            if owner is None:
                doc.warnings.append(f"line {lineno}: continuation with nothing to continue")
                continue
            owner.continuations.append((kind, text, lineno))
            continue

        while stack and stack[-1].depth >= depth:
            stack.pop()

        form = META_FORMS.get(text[:1]) if kind == "metanode" else None
        node = Node(depth, kind, text, form, lineno, blank)
        (stack[-1].children if stack else doc.roots).append(node)
        stack.append(node)

    return doc


# --- writing ----------------------------------------------------------------


def emit(doc: Document) -> str:
    h = doc.header
    out = [SOH + "MarkRight" + US + US.join([h.version, h.dialect, h.user_area]) + CR]

    def walk(node: Node) -> None:
        rail = RAIL_CONTENT if node.kind == "node" else RAIL_OTHER
        if node.blank and not node.text and node.kind == "node":
            # The line stops at the marker. There is no text for the EN to
            # separate, and a trailing one would be invisible whitespace.
            out.append(rail * node.depth + EM + MARK_BLANK)
        else:
            out.append(rail * node.depth + EM + MARKER_OF_KIND[node.kind] + EN + node.text)
        for kind, text, _ in node.continuations:
            out.append(RAIL_OTHER * node.depth + EM + MARKER_OF_KIND[kind] + EN + text)
        for child in node.children:
            walk(child)

    for root in doc.roots:
        walk(root)
    return "\n".join(out)


# --- self-check -------------------------------------------------------------

WORKED_EXAMPLE = [
    (1, "node", "first node"),
    (1, "soft", "line break"),
    (1, "hard", "paragraph break"),
    (2, "metanode", "first node metanode 1"),
    (2, "node", "first node real child"),
    (2, "soft", "line break"),
    (3, "metanode", "a metanode"),
    (2, "node", "next sibling subnode"),
    (2, "blank", ""),
    (2, "hard", "paragraph break"),
    (4, "node", "a later node"),
    (4, "soft", "line break"),
    (5, "node", "a subnode"),
    (6, "metanode", "a metanode"),
    (4, "node", "a later sibling node"),
    (2, "metanode", "first node metanode 2"),
]


def _worked_example_source() -> str:
    head = SOH + "MarkRight" + US + US.join([VERSION, "boxdraw", ""]) + CR
    body = [
        RAIL_CONTENT * depth + EM + MARK_BLANK if kind == "blank"
        else (RAIL_CONTENT if kind == "node" else RAIL_OTHER) * depth
        + EM + MARKER_OF_KIND[kind] + EN + text
        for depth, kind, text in WORKED_EXAMPLE
    ]
    return "\n".join([head] + body)


if __name__ == "__main__":
    source = _worked_example_source()
    doc = parse(source)
    again = emit(doc)

    print(f"warnings: {doc.warnings or 'none'}")
    print(f"round trip byte-identical: {again == source}")
    if again != source:
        for a, b in zip(source.split("\n"), again.split("\n")):
            if a != b:
                print(f"  in  {a!r}\n  out {b!r}")

    # Leniency: the same document authored in a console, single spaces throughout.
    console = source.replace(EM, " ").replace(EN, " ")
    lenient = parse(console)
    print(f"console form parses the same: {emit(lenient) == source}")
