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

from lint import lint
from markright import (
    KIND_OF_MARKER,
    RAIL_CONTENT,
    RAIL_OTHER,
    SEPARATORS,
    Document,
    Node,
    parse,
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


def prefix_length(raw: str) -> int:
    """How much of a line is rail, separators and marker, before the text.

    Mirrors the scan in ``markright.parse_line`` without its reporting, because
    here a malformed prefix is not news — it is what the linter is for. A line
    that is not a MarkRight line at all yields the length of whatever leading
    rail it has, which is zero, and the caller ends up pointing at the whole line.
    """
    i = 0
    while i < len(raw) and raw[i] in (RAIL_CONTENT, RAIL_OTHER):
        i += 1
    if i == 0:
        return 0
    if i < len(raw) and raw[i] in SEPARATORS:
        i += 1
    if i >= len(raw) or raw[i] not in KIND_OF_MARKER:
        return 0
    i += 1
    if i < len(raw) and raw[i] in SEPARATORS:
        i += 1
    return i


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


def diagnostics(source: str, markdown_hazards: bool = False) -> list[Diagnostic]:
    """Everything the linter reports, as ranges an editor can underline.

    Each finding underlines its whole line. ``Finding`` carries a line and no
    column, and a narrower range would have to be guessed from the message —
    pointing confidently at the wrong characters is worse than pointing broadly
    at the right ones. Giving the linter real columns is the change that would
    sharpen this, and it belongs there rather than here.

    Parse warnings are deliberately not included. Every one of them is a line the
    linter reports too, in its own vocabulary and with a code attached, so
    emitting both would double every underline in the editor.
    """
    lines = source.split("\n")
    return [
        Diagnostic(
            range=line_range(lines, finding.line),
            severity=SEVERITY.get(finding.severity, INFORMATION),
            message=finding.message,
            code=finding.code,
        )
        for finding in lint(source, markdown_hazards)
    ]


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
