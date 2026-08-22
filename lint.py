"""A lightweight MarkRight linter.

Reports, never rejects. Any sequence of characters is a valid document — that
is CommonMark's posture and MarkRight's, and it is why overlapping spans and
unpaired brackets are data rather than errors. The linter's job is to say when
something looks unintended, not to gate a parse.

Two passes. The line pass reads the source directly and catches malformed
prefixes. The tree pass reads the parsed document and catches structure that
parsed cleanly but means nothing.
"""

from dataclasses import dataclass

from hazards import indented, positions
from markright import (
    prefix_length,
    EM,
    EN,
    KIND_OF_MARKER,
    MARK_BLANK,
    META_FORMS,
    RAIL_CONTENT,
    RAIL_OTHER,
    REF_SEP,
    SEPARATORS,
    SOH,
    Document,
    Node,
    parse,
    parse_inline,
)

KEYWORDS = {
    "$heading", "$checkbox", "$checked", "$checkbox-list",
    "$ordered-list", "$unordered-list",
    "$blockquote", "$blockcode", "$collapsible", "$collapsed", "$centered",
    "$definition", "$table", "$center", "$right", "$styleclass",
}


@dataclass
class Finding:
    """One thing worth saying about one place in a document.

    Columns are one-based indices into the source line, counted in code points
    as Python counts them, and ``end`` is one past the last character — so
    ``line[column - 1:end - 1]`` is exactly what the finding is about. An editor
    wanting UTF-16 converts at its own boundary; the linter has no reason to.

    Both default to zero, which means the finding is about the whole line rather
    than any part of it. That is not a placeholder for a column nobody got round
    to: a document with no version header is missing something that has no
    position, and pointing at a character would invent precision. Callers must
    handle zero, so ``columns`` is the accessor rather than the fields.
    """

    code: str
    line: int
    severity: str          # "error" | "warn" | "info"
    message: str
    column: int = 0        # one-based; 0 for a finding about the whole line
    end: int = 0           # one-based, exclusive; 0 with column

    def columns(self, raw: str) -> tuple[int, int]:
        """The half-open span this finding covers in ``raw``, as 0-based indices.

        The whole line where no column is known, and clamped to the line either
        way — a caller slicing with the result should never need to check it.
        """
        if not self.column:
            return 0, len(raw)
        start = max(0, min(self.column - 1, len(raw)))
        return start, max(start, min(self.end - 1, len(raw)))

    def __str__(self) -> str:
        where = f"{self.line}:{self.column}" if self.column else str(self.line)
        return f"{where:>7}  {self.severity:<5} {self.code}  {self.message}"


def text_span(doc: Document, line: int) -> tuple[int, int]:
    """Where a line's own text sits, as one-based columns for a Finding.

    The passes below the line pass work from the parsed tree, which records the
    line a node came from and not the offsets within it. Pointing at the node's
    words is as narrow as they can honestly go, and it is worth going: the rail
    is never what a depth or a keyword finding is about, so leaving it out of the
    underline says something true.

    Falls back to the whole line where there is no well-formed prefix to skip.
    """
    raw = doc.source_lines[line - 1] if 0 < line <= len(doc.source_lines) else ""
    start = prefix_length(raw)
    return (0, 0) if not start else (start + 1, len(raw) + 1)


def rail_span(doc: Document, line: int) -> tuple[int, int]:
    """The rail run and its marker, for a finding about where a node sits.

    Depth and placement are written in the rail, so that is what a reader has to
    look at to fix one. Underlining the text instead would point at the part that
    is not wrong.
    """
    raw = doc.source_lines[line - 1] if 0 < line <= len(doc.source_lines) else ""
    start = prefix_length(raw)
    return (0, 0) if not start else (1, start + 1)


def literal_span(doc: Document, line: int, needle: str) -> tuple[int, int]:
    """Where ``needle`` sits in a line, falling back to the line's text.

    For findings that name a run of characters the author actually typed — a
    keyword, a link key, an unpaired delimiter. Searching the raw line for it is
    honest in a way that mapping through ``parse_inline`` would not be: the
    parser's ``plain`` has escapes resolved and delimiters removed, so an offset
    into it is not an offset into the source, and no map between them exists.

    A needle that appears more than once takes its first appearance, and one that
    does not appear at all — because it reached the finding through the parser
    with its escapes already resolved — falls back to the whole text.
    """
    raw = doc.source_lines[line - 1] if 0 < line <= len(doc.source_lines) else ""
    at = raw.find(needle, prefix_length(raw)) if needle else -1
    if at == -1:
        return text_span(doc, line)
    return at + 1, at + 1 + len(needle)


def lint_lines(doc: Document) -> list[Finding]:
    found: list[Finding] = []
    if not doc.has_header:
        found.append(Finding("MR001", 1, "error", "no version header, dialect is unknowable"))

    body = doc.source_lines[1:] if doc.has_header else doc.source_lines
    base = 2 if doc.has_header else 1

    for offset, raw in enumerate(body):
        line = offset + base
        if not raw.strip():
            continue
        if raw.startswith(SOH):
            found.append(Finding("MR002", line, "error",
                                 "version header is not the first line"))
            continue

        i = 0
        while i < len(raw) and raw[i] in (RAIL_CONTENT, RAIL_OTHER):
            i += 1
        if i == 0:
            found.append(Finding("MR003", line, "error", "no rail glyph, line is not MarkRight"))
            continue

        rails, rail_end = raw[:i], i
        if len(set(rails)) > 1:
            found.append(Finding("MR004", line, "error",
                                 "rail glyphs are mixed within one line",
                                 1, rail_end + 1))

        gap_start = i
        if i < len(raw) and raw[i] in SEPARATORS:
            i += 1
        if i >= len(raw):
            # The rail run itself, there being nothing after it to point at.
            found.append(Finding("MR005", line, "error",
                                 "rail run with no marker after it",
                                 1, rail_end + 1))
            continue
        if raw[i] not in KIND_OF_MARKER:
            found.append(
                Finding("MR005", line, "error", f"expected a marker, found {raw[i]!r}",
                        i + 1, i + 2)
            )
            continue
        # Mandatory, so its absence is an error rather than a style note. One
        # inline whitespace character, nominally EM here and EN after the
        # marker; anything else in Space_Separator parses but is not canonical.
        if gap_start == i:
            # Nothing is there to underline, so the marker it should precede is.
            found.append(
                Finding("MR025", line, "error",
                        "no separator between the rail run and the marker",
                        i + 1, i + 2)
            )
        elif raw[gap_start:i] != EM:
            found.append(
                Finding("MR006", line, "info",
                        f"separator after the rail run is {raw[gap_start:i]!r}, not EM",
                        gap_start + 1, i + 1)
            )

        marker, marker_at = raw[i], i
        kind = KIND_OF_MARKER[marker]
        i += 1
        gap_start = i
        if i < len(raw) and raw[i] in SEPARATORS:
            i += 1
        text = raw[i:]
        blank = marker == MARK_BLANK and not text
        # A ┅ line stops at the marker, so there is no separator to judge.
        if blank:
            pass
        elif gap_start == i:
            found.append(
                Finding("MR025", line, "error",
                        "no separator between the marker and the text",
                        marker_at + 1, marker_at + 2)
            )
        elif raw[gap_start:i] != EN:
            found.append(
                Finding("MR006", line, "info",
                        f"separator after the marker is {raw[gap_start:i]!r}, not EN",
                        gap_start + 1, i + 1)
            )

        heavy = rails[0] == RAIL_CONTENT
        if heavy != (kind == "node"):
            # Rail through marker: the disagreement is between the two, and
            # neither half is the one that is wrong.
            found.append(
                Finding(
                    "MR007", line, "error",
                    f"a {'heavy' if heavy else 'light'} rail cannot carry the {kind} marker",
                    1, marker_at + 2,
                )
            )
        if marker == MARK_BLANK and text:
            found.append(
                Finding("MR021", line, "warn",
                        "┅ carries text, which is what ━ is for; the text is kept "
                        "and the blank marker dropped",
                        i + 1, len(raw) + 1)
            )
        elif not blank and not text.strip():
            # A content node has ┅ available to say the emptiness was meant, so
            # a bare ━ with nothing after it is a defect rather than a question.
            # No other line type has that spelling, so none is held to it.
            content = kind == "node"
            found.append(
                Finding(
                    "MR008", line, "error" if content else "warn",
                    f"{kind} line has no text"
                    + ("; write ┅ where the emptiness is deliberate" if content else ""),
                    marker_at + 1, marker_at + 2,
                )
            )

    return found


def lint_tree(doc: Document) -> list[Finding]:
    found: list[Finding] = []

    def walk(node: Node, parent: Node | None) -> None:
        expected = 1 if parent is None else parent.depth + 1
        if node.depth != expected:
            found.append(
                Finding(
                    "MR010", node.line, "warn",
                    f"depth {node.depth} under a depth-{expected - 1} parent, "
                    f"{node.depth - expected} level(s) skipped",
                    *rail_span(doc, node.line),
                )
            )
        if node.kind == "metanode" and node.depth == 1:
            found.append(
                Finding("MR011", node.line, "error",
                        "metanode at depth 1 annotates nothing; zero-indent metadata cannot exist",
                        *rail_span(doc, node.line))
            )
        if node.kind == "metanode" and parent is not None and parent.kind == "metanode":
            found.append(
                Finding("MR012", node.line, "info", "metanode annotating a metanode",
                        *text_span(doc, node.line))
            )
        if node.kind == "metanode" and node.form is None:
            found.append(
                Finding("MR013", node.line, "info",
                        "metanode text opens with no taxonomy sigil, so it cannot be classified",
                        *text_span(doc, node.line))
            )
        if node.form == "internal":
            keyword = node.text[1:].strip().split("=")[0]
            if keyword.startswith("$") and keyword not in KEYWORDS:
                found.append(Finding("MR014", node.line, "warn", f"unknown keyword {keyword}",
                                     *literal_span(doc, node.line, keyword)))

        expansions = {
            child.text[1:].strip().split(" ")[0]: child
            for child in node.children
            if child.form == "expansion"
        }
        used = set()
        for text, line in [(node.text, node.line)] + [(t, ln) for _, t, ln in node.continuations]:
            parsed = parse_inline(text)
            for delimiter in parsed.unpaired:
                found.append(
                    Finding("MR015", line, "info",
                            f"unpaired {delimiter!r}, rendered as a literal",
                            *literal_span(doc, line, delimiter))
                )
            for span in parsed.spans:
                if span.kind != "link":
                    continue
                # An escaped one is display text, not the separator.
                cut = next(
                    (i for i in range(span.start, span.end)
                     if parsed.plain[i] == REF_SEP and i not in parsed.escaped),
                    -1,
                )
                if cut == -1:
                    continue
                key = parsed.plain[cut + 1:span.end]
                used.add(key)
                if key not in expansions:
                    found.append(
                        Finding("MR016", line, "error", f"link ref {key!r} has no expansion",
                                *literal_span(doc, line, key))
                    )
        for key in sorted(set(expansions) - used):
            found.append(
                Finding("MR017", expansions[key].line, "warn",
                        f"expansion {key!r} is never referenced",
                        *literal_span(doc, expansions[key].line, key))
            )

        for child in node.children:
            walk(child, node)

    for root in doc.roots:
        walk(root, None)
    return found


def keywords_on(node: Node) -> set[str]:
    return {
        child.text[1:].strip().split("=")[0]
        for child in node.children
        if child.kind == "metanode" and child.form == "internal"
    }


def table_on(node: Node) -> str | None:
    """A node's $table declaration: "" for an ordinary table, "headerless" for
    one declaring no column titles, None where this is not a table."""
    for child in node.children:
        if child.kind == "metanode" and child.form == "internal":
            keyword, _, value = child.text[1:].strip().partition("=")
            if keyword == "$table":
                return value
    return None


def lint_tables(doc: Document) -> list[Finding]:
    """Table findings.

    Nothing here suppresses the empty-line rule, and nothing has to infer what a
    blank meant. A cell empty on purpose says so with ┅, and a table with no
    column titles says so on its container — so no emptiness anywhere in a table
    carries structural weight, and MR008 applies to all of it unconditionally.
    """
    found: list[Finding] = []

    def walk(node: Node) -> None:
        declared = table_on(node)
        if declared is not None:
            kids = [c for c in node.children if c.kind == "node"]
            # The column titles are the first child; everything after is a row.
            headerless = declared == "headerless" or not kids
            header = None if headerless else kids[0]
            rows = kids if header is None else kids[1:]
            # The leftmost cell is the row itself, so a width counts one more
            # than the children hanging off it.
            columns = (
                0 if header is None
                else 1 + len([c for c in header.children if c.kind == "node"])
            )
            if headerless:
                found.append(
                    Finding("MR018", node.line, "info",
                            "table declares no column titles; GFM has no "
                            "headerless form, so the trip out adds an empty row",
                            *text_span(doc, node.line))
                )
            for row in rows:
                width = 1 + len([c for c in row.children if c.kind == "node"])
                if columns and width != columns:
                    found.append(
                        Finding("MR019", row.line,
                                "warn" if width > columns else "info",
                                f"row has {width} cells against {columns} columns",
                                *text_span(doc, row.line))
                    )
        for child in node.children:
            walk(child)

    for root in doc.roots:
        walk(root)
    return found


def lint_markdown_hazards(doc: Document) -> list[Finding]:
    """Text that Markdown would read as markup rather than as content.

    Off by default, because none of it is broken — the writer escapes all of
    it, and most of what looks alarming is not: `Terms apply*` reaches Markdown
    untouched, because a footnote asterisk hugs the end of a word and so can
    only ever close, and a lone run has nothing to pair with.

    This is the first rung of a maximum-deglitch mode, for a document meant to
    survive hand-editing on the Markdown side — where a backslash the author
    never wrote is a surprise worth being told about in advance.
    """
    found: list[Finding] = []

    def walk(node: Node) -> None:
        # Fenced content is verbatim on both sides, so it is never escaped and
        # reporting it would be noise.
        if "$blockcode" not in keywords_on(node):
            lines = [(node.text, node.line)]
            lines += [(text, line) for _, text, line in node.continuations]
            for text, line in lines:
                parsed = parse_inline(text)
                marks = positions(parsed.plain, parsed.escaped)
                if marks:
                    glyphs = " ".join(sorted({parsed.plain[p] for p in marks}))
                    found.append(
                        Finding("MR023", line, "info",
                                f"Markdown would read this as markup ({glyphs}); "
                                "the writer escapes it",
                                *text_span(doc, line))
                    )
                if indented(parsed.plain):
                    found.append(
                        Finding("MR024", line, "warn",
                                "text opens with four spaces or a tab, which Markdown "
                                "reads as an indented code block; no escape prevents it",
                                *text_span(doc, line))
                    )
        for child in node.children:
            walk(child)

    for root in doc.roots:
        walk(root)
    return found


def lint(source: str, markdown_hazards: bool = False) -> list[Finding]:
    doc = parse(source)
    findings = lint_lines(doc) + lint_tree(doc) + lint_tables(doc)
    # Nothing to filter. Every empty content node in a well-formed document is
    # now written ┅, including a table's, so MR008 has no exception to carve.
    if markdown_hazards:
        findings += lint_markdown_hazards(doc)
    return sorted(findings, key=lambda f: (f.line, f.code))


if __name__ == "__main__":
    import sys

    text = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    results = lint(text)
    for finding in results:
        print(finding)
    print(f"\n{len(results)} finding(s)")
