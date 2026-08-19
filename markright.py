"""MarkRight structural reader and writer.

Covers markright-glyph-spec.md (settled 2026-08-18): the version header, the
depth rail, the four line markers, the separators, the line-prefix grammar, and
the leading characters of the metadata line taxonomy.

Node text is carried verbatim — inline bracket formats are not parsed yet.
The Markdown mapping is absent; nothing in it is settled.
"""

from dataclasses import dataclass, field

# --- glyphs, per markright-glyph-spec.md §1 ---------------------------------

RAIL_CONTENT = "┋"          # ┋ heavy quadruple dash — content
RAIL_OTHER = "┊"            # ┊ light quadruple dash — everything else

MARK_NODE = "━"             # ━
MARK_META = "┄"             # ┄
MARK_SOFT = "╰"             # ╰ soft break, convenience wrapping
MARK_HARD = "└"             # └ hard break

KIND_OF_MARKER = {
    MARK_NODE: "node",
    MARK_META: "metanode",
    MARK_SOFT: "soft",
    MARK_HARD: "hard",
}
MARKER_OF_KIND = {v: k for k, v in KIND_OF_MARKER.items()}

EM, EN = " ", " "

# Read lenient, write canonical. A console collapses EM and EN to one width, so
# source authored there arrives with plain spaces and must still parse.
SEPARATORS = frozenset({EM, EN, " ", " "})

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


@dataclass
class Header:
    version: str = "0.1"
    dialect: str = ""
    user_area: str = ""


@dataclass
class Node:
    depth: int
    kind: str                                     # "node" | "metanode"
    text: str
    form: str | None = None                       # set when text opens with a sigil
    line: int = 0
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


def parse_inline(raw: str) -> Text:
    """Node text to plain text plus spans.

    Spans are a flat list, never a tree: crossing and overlapping spans are
    valid MarkRight data, so ⸤a ⹙b⸥ c⹚ stays crossed rather than being
    silently nested. Resolving that is a renderer's problem.

    An unpaired bracket stays in the text as a literal, per the error-tolerant
    parsing rule — there is no such thing as a malformed line.
    """
    chars, literal, i = [], [], 0
    while i < len(raw):
        if raw[i] == ESCAPE and i + 1 < len(raw):
            chars.append(raw[i + 1])
            literal.append(True)
            i += 2
        else:
            chars.append(raw[i])
            literal.append(False)
            i += 1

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


def parse_line(line: str, lineno: int, warnings: list) -> tuple[int, str, str] | None:
    """One source line to (depth, kind, text). None for a blank line."""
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
    if i < len(line) and line[i] in SEPARATORS:
        i += 1
    if i >= len(line) or line[i] not in KIND_OF_MARKER:
        warnings.append(f"line {lineno}: no marker after the rail run, skipped")
        return None

    kind = KIND_OF_MARKER[line[i]]
    i += 1
    if i < len(line) and line[i] in SEPARATORS:
        i += 1

    heavy = rails[0] == RAIL_CONTENT
    if heavy != (kind == "node"):
        warnings.append(f"line {lineno}: rail weight and marker disagree")

    return depth, kind, line[i:]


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
        depth, kind, text = parsed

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
        node = Node(depth, kind, text, form, lineno)
        (stack[-1].children if stack else doc.roots).append(node)
        stack.append(node)

    return doc


# --- writing ----------------------------------------------------------------


def emit(doc: Document) -> str:
    h = doc.header
    out = [SOH + "MarkRight" + US + US.join([h.version, h.dialect, h.user_area]) + CR]

    def walk(node: Node) -> None:
        rail = RAIL_CONTENT if node.kind == "node" else RAIL_OTHER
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
    (2, "hard", "paragraph break"),
    (4, "node", "a later node"),
    (4, "soft", "line break"),
    (5, "node", "a subnode"),
    (6, "metanode", "a metanode"),
    (4, "node", "a later sibling node"),
    (2, "metanode", "first node metanode 2"),
]


def _worked_example_source() -> str:
    head = SOH + "MarkRight" + US + US.join(["0.1", "boxdraw", ""]) + CR
    body = [
        (RAIL_CONTENT if kind == "node" else RAIL_OTHER) * depth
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
