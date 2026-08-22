"""Editor features for MarkRight, computed from source text alone.

Nothing here imports an LSP library or knows what an editor is. Each function
takes a document's source and returns plain dataclasses, so the whole feature
surface is testable by calling it — no protocol, no server, no client to drive.
``lsp_server.py`` is the only module that translates these into wire types.

That split is the point of the layer. The interesting part of a language server
is deciding what a construct *means*; the JSON-RPC around it is plumbing. Keeping
them apart means a bug in a fold range is a unit test rather than a session with
an editor attached.

Positions are LSP-native — zero-based lines, zero-based UTF-16 code units for
characters — and the conversion happens here rather than at the boundary, so
there is exactly one place in the project where the off-by-one lives. MarkRight
itself counts lines from one, as ``Finding.line`` and ``Node.line`` do, so every
crossing is marked in the code below.

UTF-16 is not pedantry for this language. LSP measures a character offset in
UTF-16 code units, and MarkRight's rail and marker glyphs are all outside ASCII;
the box-drawing rail sits in the BMP and costs one unit, but a document is free
to contain astral characters, and an emoji ahead of a span would shift every
column after it if offsets were counted in code points.
"""

from dataclasses import dataclass, field

from lint import KEYWORDS, lint
from markright import (
    CLOSERS,
    ESCAPE,
    INLINE_PAIRS,
    KIND_OF_MARKER,
    MARK_BLANK,
    MARK_META,
    MARK_NODE,
    META_FORMS,
    OPENERS,
    RAIL_CONTENT,
    RAIL_OTHER,
    Document,
    Node,
    parse,
    prefix_length,
    source_spans,
)

# LSP DiagnosticSeverity. The linter's vocabulary is the wider one — it has no
# "hint" — so the mapping only ever narrows.
ERROR, WARNING, INFORMATION = 1, 2, 3

SEVERITY = {"error": ERROR, "warn": WARNING, "info": INFORMATION}

# LSP SymbolKind. MarkRight has one structural unit, the node, so the choice is
# about what an outline should *look* like rather than about kinds the language
# actually distinguishes. A content node is a String — the outline shows its
# text — and a metanode is a Property, which is what a directive about a node is.
STRING, PROPERTY = 15, 7


@dataclass(frozen=True)
class Position:
    line: int           # zero-based
    character: int      # zero-based, UTF-16 code units


@dataclass(frozen=True)
class Range:
    start: Position
    end: Position


@dataclass(frozen=True)
class Diagnostic:
    range: Range
    severity: int
    message: str
    code: str = ""


@dataclass
class Symbol:
    name: str
    kind: int
    range: Range                # the node and everything under it
    selection: Range            # just this node's own text
    detail: str = ""
    children: list["Symbol"] = field(default_factory=list)


@dataclass(frozen=True)
class Fold:
    start_line: int             # zero-based
    end_line: int               # zero-based, inclusive


def utf16_len(text: str) -> int:
    """How many UTF-16 code units a string occupies, which is what LSP counts.

    Every character outside the Basic Multilingual Plane is a surrogate pair and
    so costs two. ``str`` in Python counts code points, so the two agree until a
    document contains an emoji or a rarer CJK character.
    """
    return len(text.encode("utf-16-le")) // 2


def line_range(lines: list[str], line: int, skip_prefix: bool = False) -> Range:
    """A range covering one whole line, counted from one on the way in.

    ``skip_prefix`` starts the range at the node's text instead, which is what a
    symbol's selection wants: clicking an outline entry should land on the words,
    not on the rail that carries them.
    """
    index = line - 1
    raw = lines[index] if 0 <= index < len(lines) else ""
    start = utf16_len(raw[:prefix_length(raw)]) if skip_prefix else 0
    return Range(Position(index, start), Position(index, utf16_len(raw)))


def span_range(lines: list[str], line: int, start: int, end: int) -> Range:
    """A range over part of one line, given 0-based code-point indices into it.

    The one place code points become UTF-16 code units. Everything upstream —
    the linter, the parser — counts characters the way Python does, and this is
    where that meets a protocol that counts them the way JavaScript does.
    """
    index = line - 1
    raw = lines[index] if 0 <= index < len(lines) else ""
    return Range(
        Position(index, utf16_len(raw[:start])),
        Position(index, utf16_len(raw[:end])),
    )


def diagnostics(source: str, markdown_hazards: bool = False) -> list[Diagnostic]:
    """Everything the linter reports, as ranges an editor can underline.

    The finding places its own columns, because only the linter knows what each
    one is about — a separator finding underlines the separator, a depth finding
    the rail, a keyword finding the keyword. Where it declines to place them the
    span is the whole line, which is the right answer rather than a missing one:
    a document with no version header is missing something that has no position.

    Parse warnings are deliberately not included. Every one of them is a line the
    linter reports too, in its own vocabulary and with a code attached, so
    emitting both would double every underline in the editor.
    """
    lines = source.split("\n")
    found = []
    for finding in lint(source, markdown_hazards):
        index = finding.line - 1
        raw = lines[index] if 0 <= index < len(lines) else ""
        found.append(Diagnostic(
            range=span_range(lines, finding.line, *finding.columns(raw)),
            severity=SEVERITY.get(finding.severity, INFORMATION),
            message=finding.message,
            code=finding.code,
        ))
    return found


def _last_line(node: Node) -> int:
    """The last source line this node occupies, its continuations and subtree
    included. One-based, like ``Node.line``."""
    last = node.line
    for _, _, line in node.continuations:
        last = max(last, line)
    for child in node.children:
        last = max(last, _last_line(child))
    return last


def _symbol(node: Node, lines: list[str]) -> Symbol:
    name = node.text.strip() or ("┅" if node.blank else "━")
    return Symbol(
        name=name,
        kind=PROPERTY if node.kind == "metanode" else STRING,
        range=Range(
            line_range(lines, node.line).start,
            line_range(lines, _last_line(node)).end,
        ),
        selection=line_range(lines, node.line, skip_prefix=True),
        detail=node.form or "",
        children=[_symbol(child, lines) for child in node.children],
    )


def symbols(source: str) -> list[Symbol]:
    """The document outline, which is just the node tree renamed.

    MarkRight needs no heuristic for this. A Markdown outline has to infer
    nesting from heading levels that authors skip and reuse; here the depth is
    written on every line, so the tree the parser already built *is* the outline.
    """
    document = parse(source)
    lines = source.split("\n")
    return [_symbol(root, lines) for root in document.roots]


def _folds(node: Node, found: list[Fold]) -> None:
    end = _last_line(node)
    # A fold that ends where it starts would render as a collapse control on a
    # line with nothing under it.
    if end > node.line:
        found.append(Fold(node.line - 1, end - 1))
    for child in node.children:
        _folds(child, found)


def folding(source: str) -> list[Fold]:
    """Where an editor may collapse the tree — every node that has a subtree."""
    found: list[Fold] = []
    for root in parse(source).roots:
        _folds(root, found)
    return found


def document(source: str) -> Document:
    """The parse, for a caller that wants the tree rather than a feature."""
    return parse(source)


# --- semantic tokens ---------------------------------------------------------

# The structural types are LSP's own, so a stock theme colours them without
# being taught anything: a rail recedes like a comment, a marker reads like an
# operator, a sigil like a decorator. The inline types are MarkRight's own kind
# names, taken straight from the table that defines them so the two cannot drift
# apart. A client that has no theme rule for "bold" simply leaves it unstyled —
# the delimiters around it are still coloured, which is the part that matters
# for reading structure.
STRUCTURAL = ["comment", "operator", "decorator", "keyword", "macro"]
TOKEN_TYPES = STRUCTURAL + [kind for kind, _, _ in INLINE_PAIRS]
TOKEN_INDEX = {name: i for i, name in enumerate(TOKEN_TYPES)}

# The metanode forms whose text is prose about a node rather than markup, and so
# is painted as prose however it happens to be punctuated.
PROSE_FORMS = {"comment", "description"}


@dataclass(frozen=True)
class Token:
    line: int           # zero-based
    start: int          # zero-based, UTF-16 code units
    length: int         # UTF-16 code units
    type: int           # index into TOKEN_TYPES


def paint(raw: str) -> list[str | None]:
    """One token type per character of a line, or None where it takes no colour.

    A per-character canvas rather than a list of spans, because MarkRight lets
    spans cross — ⸤a ⹙b⸥ c⹚ is valid and deliberately not nested — while LSP
    requires the tokens it is given to be disjoint. Painting resolves that
    without having to reject anything the language allows: later paint covers
    earlier, and ``source_spans`` is ordered outermost-first, so the innermost
    span is the one left showing.
    """
    canvas: list[str | None] = [None] * len(raw)

    def cover(start: int, end: int, name: str) -> None:
        for at in range(max(0, start), min(end, len(raw))):
            canvas[at] = name

    for span in source_spans(raw):
        cover(span.start, span.end, span.kind)
        # The delimiters are structure rather than content, and keeping them
        # legible is what makes an unbalanced one visible while it is being typed.
        cover(span.start, span.start + 1, "operator")
        cover(span.end - 1, span.end, "operator")

    prefix = prefix_length(raw)
    if prefix:
        at = 0
        while at < len(raw) and raw[at] in (RAIL_CONTENT, RAIL_OTHER):
            canvas[at] = "comment"
            at += 1
        marker = next((i for i in range(at, prefix) if raw[i] in KIND_OF_MARKER), None)
        if marker is not None:
            canvas[marker] = "operator"

        text = raw[prefix:]
        sigil = text[:1]
        if sigil in META_FORMS:
            canvas[prefix] = "decorator"
            if META_FORMS[sigil] in PROSE_FORMS:
                cover(prefix + 1, len(raw), "comment")
            elif META_FORMS[sigil] == "internal":
                keyword = text[1:].strip().split("=")[0]
                if keyword.startswith("$"):
                    at = raw.find(keyword, prefix)
                    if at != -1:
                        cover(at, at + len(keyword), "keyword")

    # Last, so an escape stays visible whatever it sits inside — it is the one
    # character whose whole job is to be noticed by a reader and not a parser.
    for at, character in enumerate(raw):
        if character == ESCAPE:
            canvas[at] = "macro"
    return canvas


def line_tokens(raw: str, line: int) -> list[Token]:
    """The painted canvas of one line, coalesced into runs."""
    canvas = paint(raw)
    tokens, at = [], 0
    while at < len(canvas):
        name = canvas[at]
        end = at
        while end < len(canvas) and canvas[end] == name:
            end += 1
        if name is not None:
            start = utf16_len(raw[:at])
            tokens.append(Token(
                line=line - 1,
                start=start,
                length=utf16_len(raw[:end]) - start,
                type=TOKEN_INDEX[name],
            ))
        at = end
    return tokens


def tokens(source: str) -> list[Token]:
    """Highlighting for the whole document, from the parser rather than a grammar.

    This is the feature that most repays serving no editor in particular. The
    alternative is a TextMate grammar for VS Code and a Tree-sitter grammar for
    Neovim, each a second, regex-shaped approximation of a language whose real
    definition is a few modules away — and each free to disagree with it, and
    with the other, about exactly the crossing spans and escape runs that are
    hardest to get right. Here the highlighter and the transpiler read the same
    tables and the same scan.
    """
    found: list[Token] = []
    for offset, raw in enumerate(source.split("\n")):
        if raw:
            found.extend(line_tokens(raw, offset + 1))
    return found


# --- hover -------------------------------------------------------------------

# Keyed on the constants rather than the glyphs, so a marker that moves takes
# its explanation with it.
MARKER_HELP = {
    MARK_NODE: "**Content node** — a node carrying text, on the heavy rail.",
    MARK_BLANK: "**Blank node** — a content node whose emptiness is deliberate. "
                f"Written instead of `{MARK_NODE}` so a reader can tell an "
                "intended gap from a line where something went missing.",
    MARK_META: "**Metanode** — metadata about the node above it, on the light rail.",
}

SIGIL_HELP = {
    "internal": "**Internal attribute** — a directive that changes how the node "
                "renders. Its keyword is looked up in the vocabulary.",
    "external": "**External attribute** — metadata carried alongside the node "
                "rather than changing how it renders.",
    "expansion": "**Expansion** — defines a link reference that a `⸉…⸊` "
                 "elsewhere in the subtree can point at by key.",
    "comment": "**Comment** — never meant to be seen. It survives the trip to "
               "Markdown as an HTML comment and contributes nothing visible.",
    "description": "**Description** — prose about the node, which unlike a "
                   "comment *can* be displayed. Takes no markup: anything "
                   "tag-shaped in it is escaped rather than parsed.",
}

KEYWORD_HELP = {
    "$heading": "Renders the node as a heading, at a level taken from its depth.",
    "$checkbox": "Renders the node as a task-list item.",
    "$checked": "Marks a `$checkbox` node as done.",
    "$checkbox-list": "Renders the children as a task list.",
    "$ordered-list": "Renders the children as a numbered list.",
    "$unordered-list": "Renders the children as a bulleted list.",
    "$blockquote": "Renders the node as a block quote.",
    "$blockcode": "Renders the node verbatim as a fenced code block. Its "
                  "content is never escaped, on either side of the trip.",
    "$collapsible": "Renders the node as a disclosure that starts open.",
    "$collapsed": "Renders the node as a disclosure that starts closed.",
    "$centered": "Centres the node.",
    "$definition": "Renders the node as a definition list entry.",
    "$table": "Declares the node a table container. `=headerless` says the "
              "first child is a row rather than the column titles.",
    "$center": "Centres a table column.",
    "$right": "Right-aligns a table column.",
    "$styleclass": "Attaches a style class to the node.",
}

INLINE_HELP = {kind: f"**{kind.capitalize()}** — `{opener}…{closer}`"
               for kind, opener, closer in INLINE_PAIRS}


@dataclass(frozen=True)
class Hover:
    contents: str       # Markdown
    range: Range


def code_point_at(raw: str, character: int) -> int:
    """A UTF-16 column back to an index into the line.

    The inverse of the conversion everything else here does, and needed because
    a hover arrives in the client's coordinates and has to be answered in the
    parser's. A column landing inside a surrogate pair resolves to the character
    containing it rather than being an error.
    """
    at = 0
    for index, glyph in enumerate(raw):
        if at >= character:
            return index
        at += utf16_len(glyph)
    return len(raw)


def hover(source: str, line: int, character: int) -> Hover | None:
    """What the construct under the cursor is, in a sentence or two.

    Hover earns its place in a language written in glyphs. Every other markup
    has a name a reader can say and search for; `⸆` and `┅` have to be looked
    up, and the reason a language server exists at all is so that lookup is not
    a second window.
    """
    lines = source.split("\n")
    if not 0 <= line < len(lines):
        return None
    raw = lines[line]
    at = code_point_at(raw, character)
    if at >= len(raw):
        return None

    def answer(start: int, end: int, text: str) -> Hover:
        return Hover(text, span_range(lines, line + 1, start, end))

    prefix = prefix_length(raw)
    glyph = raw[at]

    if prefix and at < prefix:
        if glyph in (RAIL_CONTENT, RAIL_OTHER):
            depth = len(raw) - len(raw.lstrip(RAIL_CONTENT + RAIL_OTHER))
            weight = "heavy, carrying content" if glyph == RAIL_CONTENT else "light"
            end = depth
            return answer(0, end, f"**Rail**, depth {depth} — {weight}.")
        if glyph in KIND_OF_MARKER:
            return answer(at, at + 1, MARKER_HELP.get(glyph, "**Marker**"))

    if prefix and at == prefix and glyph in META_FORMS:
        return answer(at, at + 1, SIGIL_HELP[META_FORMS[glyph]])

    if glyph == ESCAPE:
        return answer(at, at + 1, "**Escape** — the next character is data, not "
                                  "markup. A run of N leaves N-1 as literals.")

    # A keyword, if the cursor is anywhere inside one.
    if prefix and raw[prefix:prefix + 1] in META_FORMS:
        keyword = raw[prefix + 1:].strip().split("=")[0]
        start = raw.find(keyword, prefix)
        if keyword.startswith("$") and start <= at < start + len(keyword):
            known = KEYWORD_HELP.get(keyword)
            if known:
                body = f"`{keyword}` — {known}"
            else:
                # The vocabulary is closed and short, so listing it is more use
                # than guessing at what was meant.
                body = (f"`{keyword}` is not a known keyword.\n\nThe vocabulary is: "
                        + ", ".join(f"`{k}`" for k in sorted(KEYWORDS)) + ".")
            return answer(start, start + len(keyword), body)

    if glyph in OPENERS or glyph in CLOSERS:
        kind = OPENERS.get(glyph) or CLOSERS[glyph]
        for span in source_spans(raw):
            if span.start == at or span.end - 1 == at:
                return answer(span.start, span.end, INLINE_HELP[kind])
        # Both ways a delimiter can end up as text, which are worth telling
        # apart: one the author asked for, one they probably did not.
        why = ("Escaped, so it is data rather than a delimiter."
               if at and raw[at - 1] == ESCAPE else
               "Unpaired, so it renders as a literal.")
        return answer(at, at + 1, f"{INLINE_HELP[kind]}\n\n{why}")
    return None
