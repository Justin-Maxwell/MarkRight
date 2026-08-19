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

from markright import (
    EM,
    EN,
    KIND_OF_MARKER,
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

# Structural nodes carry no text of their own: a table's column-title node, and
# each of its row nodes. Flagging them as empty would be noise.
STRUCTURAL = {"$table"}


@dataclass
class Finding:
    code: str
    line: int
    severity: str          # "error" | "warn" | "info"
    message: str

    def __str__(self) -> str:
        return f"{self.line:>4}  {self.severity:<5} {self.code}  {self.message}"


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
            found.append(Finding("MR002", line, "error", "version header is not the first line"))
            continue

        i = 0
        while i < len(raw) and raw[i] in (RAIL_CONTENT, RAIL_OTHER):
            i += 1
        if i == 0:
            found.append(Finding("MR003", line, "error", "no rail glyph, line is not MarkRight"))
            continue

        rails = raw[:i]
        if len(set(rails)) > 1:
            found.append(Finding("MR004", line, "error", "rail glyphs are mixed within one line"))

        gap_start = i
        if i < len(raw) and raw[i] in SEPARATORS:
            i += 1
        if i >= len(raw):
            found.append(Finding("MR005", line, "error", "rail run with no marker after it"))
            continue
        if raw[i] not in KIND_OF_MARKER:
            found.append(
                Finding("MR005", line, "error", f"expected a marker, found {raw[i]!r}")
            )
            continue
        if raw[gap_start:i] != EM:
            found.append(Finding("MR006", line, "info", "separator after the rail run is not EM"))

        kind = KIND_OF_MARKER[raw[i]]
        i += 1
        gap_start = i
        if i < len(raw) and raw[i] in SEPARATORS:
            i += 1
        if raw[gap_start:i] != EN:
            found.append(Finding("MR006", line, "info", "separator after the marker is not EN"))

        heavy = rails[0] == RAIL_CONTENT
        if heavy != (kind == "node"):
            found.append(
                Finding(
                    "MR007", line, "error",
                    f"a {'heavy' if heavy else 'light'} rail cannot carry the {kind} marker",
                )
            )
        if not raw[i:].strip():
            found.append(Finding("MR008", line, "warn", f"{kind} line has no text"))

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
                )
            )
        if node.kind == "metanode" and node.depth == 1:
            found.append(
                Finding("MR011", node.line, "error",
                        "metanode at depth 1 annotates nothing; zero-indent metadata cannot exist")
            )
        if node.kind == "metanode" and parent is not None and parent.kind == "metanode":
            found.append(
                Finding("MR012", node.line, "info", "metanode annotating a metanode")
            )
        if node.kind == "metanode" and node.form is None:
            found.append(
                Finding("MR013", node.line, "info",
                        "metanode text opens with no taxonomy sigil, so it cannot be classified")
            )
        if node.form == "internal":
            keyword = node.text[1:].strip().split("=")[0]
            if keyword.startswith("$") and keyword not in KEYWORDS:
                found.append(Finding("MR014", node.line, "warn", f"unknown keyword {keyword}"))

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
                            f"unpaired {delimiter!r}, rendered as a literal")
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
                        Finding("MR016", line, "error", f"link ref {key!r} has no expansion")
                    )
        for key in sorted(set(expansions) - used):
            found.append(
                Finding("MR017", expansions[key].line, "warn",
                        f"expansion {key!r} is never referenced")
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


def lint_tables(doc: Document) -> tuple[list[Finding], set[int]]:
    """Table findings, and the lines whose emptiness is structural.

    A table's column-title node and its row nodes carry no text by design, so
    the empty-line rule has to know about them or it reports noise on every
    table in the document.
    """
    found: list[Finding] = []
    quiet: set[int] = set()

    def walk(node: Node) -> None:
        kids = [c for c in node.children if c.kind == "node"]
        if kids and "$table" in keywords_on(kids[0]):
            header, rows = kids[0], kids[1:]
            # The leftmost cell is the row itself, and the leftmost column title
            # is the $table node, so each counts one more than its children.
            further = [c for c in header.children if c.kind == "node"]
            columns = 0 if not (header.text or further) else 1 + len(further)
            quiet.add(header.line)
            if node.text == "table title":
                found.append(
                    Finding("MR020", node.line, "info",
                            "table title is the placeholder; it is not drawn")
                )
            if not columns:
                found.append(
                    Finding("MR018", header.line, "info",
                            "table has no column titles; GFM has no headerless form")
                )
            for row in rows:
                width = 1 + len([c for c in row.children if c.kind == "node"])
                if columns and width != columns:
                    found.append(
                        Finding("MR019", row.line,
                                "warn" if width > columns else "info",
                                f"row has {width} cells against {columns} columns")
                    )
        for child in node.children:
            walk(child)

    for root in doc.roots:
        walk(root)
    return found, quiet


def lint(source: str) -> list[Finding]:
    doc = parse(source)
    table_findings, quiet = lint_tables(doc)
    findings = [
        f for f in lint_lines(doc) + lint_tree(doc)
        if not (f.code == "MR008" and f.line in quiet)
    ] + table_findings
    return sorted(findings, key=lambda f: (f.line, f.code))


if __name__ == "__main__":
    import sys

    text = open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else sys.stdin.read()
    results = lint(text)
    for finding in results:
        print(finding)
    print(f"\n{len(results)} finding(s)")
