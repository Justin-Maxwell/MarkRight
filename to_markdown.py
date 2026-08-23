"""MarkRight to GFM.

Block mapping, per Justin 2026-08-19.

A list keyword scopes to the subtree, not to the node carrying it: it says how
this node's *children* present, and never that the node itself takes a bullet.
Whether a node takes a bullet is decided entirely by its parent.

    $heading                       ATX heading, level from node depth
    $unordered-list                every child takes a bullet, leaves included
    $ordered-list                  every child takes a number
    otherwise                      a child takes a bullet only when it has
                                   children of its own, because Markdown has
                                   no other carrier for that level

Once a node is a list item, its whole subtree stays in the list — dropping back
to a paragraph would lose the level.

Superscript, subscript, disclosure widgets, centring, an opaque class and a
definition list are all emitted as HTML, because no Markdown flavour spells
any of them another way. MarkRight's rule against HTML governs MarkRight's
own syntax; what the Markdown side carries is Markdown's business.
See markright-markdown-mapping.md §8.
"""

import hazards
from markright import (
    CHIP_SEP,
    REF_SEP,
    Document,
    Node,
    Span,
    parse,
    parse_inline,
)

# U+2060 WORD JOINER. Zero width, White_Space=No, NFKC-stable, and unlike ZWJ it
# carries no shaping semantics. Only ever emitted between two delimiter runs that
# would otherwise merge into one the reader cannot split.
JOINER = "⁠"

# An untitled table's container is written ┅ — blank because the author had no
# caption to give, which is a thing the format can now say outright. It used to
# hold the placeholder string "table title", carried only so the container would
# not be an empty node, and suppressed on the way out so it never rendered.

# Markdown has two spellings for each of emphasis and strong, and both render
# identically — _x_ and *x* are both <em>, __x__ and **x** both <strong>. That
# spare spelling is what carries underline and highlight, so they survive the
# trip instead of collapsing into italic and bold.
DELIMITERS = {
    "bold": ("**", "**"),
    "italic": ("*", "*"),
    "underline": ("_", "_"),
    "highlight": ("__", "__"),
    "strike": ("~~", "~~"),
    "chip": ("`", "`"),
    # No Markdown flavour spells these. HTML is how Markdown does them, and
    # MarkRight's no-HTML rule is about MarkRight's own syntax, not about what
    # the Markdown side may contain. The caret and single-tilde spellings were
    # measured and both fail: the caret is literal everywhere, and a single
    # tilde is read as strikethrough by marko, per the GFM spec, while
    # markdown-it and mistune want two — so the same bytes mean different
    # things in different readers.
    "super": ("<sup>", "</sup>"),
    "sub": ("<sub>", "</sub>"),
}
# Underscore will not emphasise inside a word, so a span with an alphanumeric
# against either edge falls back to the asterisk form — and loses the underline
# or highlight distinction when it does. Measured across markdown-it-py,
# mistune, marko and Python-Markdown; see renderers.py.
INTRAWORD_FALLBACK = {"_": "*", "__": "**"}
COLLAPSES_TO = {"underline": "italic", "highlight": "bold"}


def table_of(node: Node) -> str | None:
    """A node's $table declaration: "" for an ordinary table, "headerless" for
    one that declares no column titles, None where this is not a table at all.

    The keyword sits on the container, which is the thing it describes. Putting
    it on the first column title made a table-level fact the property of one
    cell, and left alignment on that column fighting it for the same node.
    """
    for child in node.children:
        if child.kind == "metanode" and child.form == "internal":
            keyword, _, value = child.text[1:].strip().partition("=")
            if keyword == "$table":
                return value
    return None


def table_header(node: Node) -> Node | None:
    """A table's column-titles row, which is its first child — or None where it
    declares none. Not a test for being a table: a headerless one returns None
    too, so use table_of for that."""
    if table_of(node) != "":
        return None
    kids = [c for c in node.children if c.kind == "node"]
    return kids[0] if kids else None


LIST_KEYWORDS = frozenset({"$ordered-list", "$unordered-list", "$checkbox-list"})


def list_container(node: Node) -> bool:
    """A blank node whose only job is to carry a list keyword.

    A Markdown list has no title, so the node standing for one has no text —
    it exists to give the list a level of its own and somewhere to put the
    keyword, exactly as an untitled table's container does. Emitting it as a
    line would put an empty paragraph before a top-level list, and an empty
    bullet before a nested one.

    A node that carries a list keyword *and* text is a different thing: a real
    node whose children happen to be a list. That one still renders itself.
    """
    if node.text or not node.blank:
        return False
    return bool(LIST_KEYWORDS & {
        child.text[1:].strip().split("=")[0]
        for child in node.children
        if child.kind == "metanode" and child.form == "internal"
    })


def keywords_of(node: Node) -> set[str]:
    """Internal-attribute keywords declared on a node's metanode children."""
    return {
        child.text[1:].strip().split("=")[0]
        for child in node.children
        if child.kind == "metanode" and child.form == "internal"
    }


class Attributes:
    def __init__(self, metanodes: list[Node], warnings: list[str]):
        self.keywords: set[str] = set()
        self.values: dict[str, str] = {}
        self.expansions: dict[str, str] = {}
        self.comments: list[str] = []
        self.description: str | None = None
        for meta in metanodes:
            body = meta.text[1:].strip() if meta.form else meta.text
            if meta.form == "internal":
                keyword, _, value = body.partition("=")
                self.keywords.add(keyword)
                if value:
                    self.values[keyword] = value
            elif meta.form == "expansion":
                key, _, target = body.partition(" ")
                self.expansions[key] = target.strip()
            elif meta.form == "external":
                warnings.append(f"dropped external attribute, no GFM carrier: {body}")
            elif meta.form == "description":
                self.description = body
            elif meta.form == "comment":
                # An HTML comment is exactly right here: never rendered is the
                # comment form's defining property rather than a shortcoming.
                self.comments.append(body)


# Inside an HTML block, Markdown inline syntax is not processed — `**bold**`
# renders literally — so a cell in an HTML table carries its markup as HTML too.
# That is an upgrade rather than a cost: underline and highlight get their own
# elements instead of riding the emphasis spellings, and tags cannot collide, so
# neither the joiner nor the flanking rules apply here.
ELEMENTS = {
    "bold": "strong",
    "italic": "em",
    "strike": "s",
    "chip": "code",
    "super": "sup",
    "sub": "sub",
}

# Underline and highlight have two routes, and which one is used is a switch.
#
#   dedicated   <u> and <mark>, everywhere — the elements that actually mean
#               underline and highlight, at the cost of HTML in plain Markdown
#   emphasis    the underscore spellings in Markdown, and in HTML the
#               presentational <i> and <b> rather than <em> and <strong>,
#               because the text is being drawn as italic without meaning
#               emphasis
#
# The emphasis route keeps the distinction across a round trip with a data
# attribute. A bare markright="…" attribute parses identically everywhere but is
# non-conforming HTML; data-* is the spec's own mechanism for author data.
DEDICATED = {"underline": "u", "highlight": "mark"}
PRESENTATIONAL = {"underline": "i", "highlight": "b"}
MARKRIGHT_ATTRIBUTE = "data-markright"

# A spoiler is entirely MarkRight's idea. No Markdown flavour spells one, and
# HTML has no element that means it — GitHub and Discord's ⟨bars⟩ were measured
# and are literal text in all four implementations. So it is a span carrying the
# same attribute that already carries underline and highlight, which is what
# makes it survive the round trip; the class is there so a site's own CSS can
# actually hide it.
#
# It is *carried*, not hidden: no renderer conceals a plain span. That is an
# honest limit rather than a failure — being dropped with a warning, which is
# what happened before, lost the author's intent altogether.
SPOILER_TAG = "span"
SPOILER_ATTRIBUTES = f' class="spoiler" {MARKRIGHT_ATTRIBUTE}="spoiler"'

# A description is prose about a node, and unlike a comment it is meant to be
# seen — so it renders, with the attribute making it recoverable. Suppressed, it
# becomes a marked comment so an ordinary comment stays distinguishable.
DESCRIPTION_MARK = "markright:description"


class Options:
    """Transpiler settings. See DEDICATED above.

    descriptions_as_comments sends a description to an HTML comment instead of
    a paragraph, for a reader who wants them carried but never shown. Both
    round-trip: a suppressed description keeps a marker so it is not confused
    with an ordinary comment, which is also an HTML comment.
    """

    def __init__(self, dedicated_marks: bool = False,
                 descriptions_as_comments: bool = False):
        self.dedicated_marks = dedicated_marks
        self.descriptions_as_comments = descriptions_as_comments


DEFAULT = Options()


def prepare_spans(raw: str, warnings: list[str]):
    """Shared span preparation for both emitters.

    Returns the plain text, the spans to draw, the positions a link's ref key
    occupies, and each link's key.
    """
    text = parse_inline(raw)
    plain, spans = text.plain, list(text.spans)

    # A zero-length span carries nothing and would emit a delimiter that never
    # closes, which the reader would then take as opening at that point.
    spans = [s for s in spans if s.end > s.start]

    # Two same-kind spans that touch have to become one. Markdown cannot write
    # ⹙a⹚⹙b⹚ — the closing and opening delimiters collide into ** and the
    # reader takes that as bold. They wear the same formatting either way.
    merged: list[Span] = []
    for span in sorted(spans, key=lambda s: (s.kind, s.start)):
        if merged and merged[-1].kind == span.kind and span.start <= merged[-1].end:
            merged[-1].end = max(merged[-1].end, span.end)
        else:
            merged.append(Span(span.kind, span.start, span.end))
    spans = sorted(merged, key=lambda s: (s.start, -s.end))

    # A link's ref key is markup, not content: ⸉display⸈¹⸊ carries its target on
    # a sibling metanode, so the key is suppressed and resolved at close.
    suppressed, refkey = set(), {}
    for span in [s for s in spans if s.kind == "link"]:
        # An escaped one is display text, not the separator.
        cut = next(
            (i for i in range(span.start, span.end)
             if plain[i] == REF_SEP and i not in text.escaped),
            -1,
        )
        if cut != -1:
            suppressed.update(range(cut, span.end))
            refkey[span.start] = plain[cut + 1:span.end]

    return plain, spans, suppressed, refkey, text.escaped


def html_tag(kind: str, options: Options) -> tuple[str, str]:
    """The element a span becomes inside an HTML block."""
    if kind == "spoiler":
        return SPOILER_TAG, SPOILER_ATTRIBUTES
    if kind in DEDICATED:
        if options.dedicated_marks:
            return DEDICATED[kind], ""
        # Presentational rather than semantic: the text is drawn as italic or
        # bold without meaning emphasis, and the attribute keeps which one it
        # really was so the round trip does not lose it.
        return PRESENTATIONAL[kind], f' {MARKRIGHT_ATTRIBUTE}="{kind}"'
    return ELEMENTS[kind], ""


def render_inline_html(raw: str, expansions: dict, warnings: list[str],
                       options: Options = DEFAULT) -> str:
    """Spans as HTML elements, for content inside an HTML block."""
    # No Markdown is parsed inside an HTML block, so nothing here needs the
    # backslash protection the Markdown path applies — the escaping that
    # matters is &, < and >, applied below.
    plain, spans, suppressed, refkey, _ = prepare_spans(raw, warnings)

    def opener(span: Span) -> str:
        if span.kind == "link":
            target = expansions.get(refkey.get(span.start, ""), "")
            if not target:
                warnings.append(f"link ref {refkey.get(span.start, '')!r} has no expansion")
            return f'<a href="{target}">'
        tag, attribute = html_tag(span.kind, options)
        return f"<{tag}{attribute}>"

    def closer(span: Span) -> str:
        if span.kind == "link":
            return "</a>"
        return f"</{html_tag(span.kind, options)[0]}>"

    out: list[str] = []
    stack: list[Span] = []
    for pos in range(len(plain) + 1):
        if [s for s in stack if s.end == pos]:
            # Crossing spans still have to nest, but HTML tags never merge into
            # one another, so the close and reopen needs no separator.
            cut = min(stack.index(s) for s in stack if s.end == pos)
            reopen = [s for s in stack[cut:] if s.end != pos]
            for span in reversed(stack[cut:]):
                out.append(closer(span))
            del stack[cut:]
            for span in reopen:
                out.append(opener(span))
                stack.append(span)
        for span in [s for s in spans if s.start == pos]:
            out.append(opener(span))
            stack.append(span)
        if pos < len(plain) and pos not in suppressed:
            out.append(
                plain[pos].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            )
    return "".join(out)


def render_inline(raw: str, expansions: dict, warnings: list[str],
                  options: Options = DEFAULT, at_line_start: bool = True) -> str:
    plain, spans, suppressed, refkey, escaped = prepare_spans(raw, warnings)

    # MarkRight spells its formatting with brackets, so * _ ` [ are ordinary
    # text here — and text Markdown would read as markup. A backslash is
    # Markdown's own mechanism and returns the exact character, where
    # substituting a lookalike would not.
    #
    # Inside a code span a backslash is literal, so protection stops at its
    # edges; content there is verbatim to Markdown and needs none.
    in_code = {p for s in spans if s.kind == "chip" for p in range(s.start, s.end)}
    protect = hazards.positions(plain, escaped, at_line_start) - in_code
    if hazards.indented(plain):
        warnings.append(
            "node text opens with four spaces or a tab, which Markdown reads as "
            "an indented code block; no escape prevents that"
        )

    def delimiter_for(span: Span) -> tuple[str, str]:
        if span.kind == "link":
            return ("", "")    # carries its target, not a delimiter pair
        if span.kind == "spoiler":
            # HTML, the way sub, sup and details are — no Markdown flavour
            # spells one. Tags never merge, so no flanking or joiner applies.
            tag, attributes = html_tag(span.kind, options)
            return (f"<{tag}{attributes}>", f"</{tag}>")
        if span.kind == "chip":
            # A code span closes on a run of exactly the length that opened it,
            # so content holding backticks needs a longer fence — otherwise the
            # content ends the span early and the rest of the line is markup.
            # Content that begins or ends with one also needs a space inside,
            # which the reader strips again.
            content = plain[span.start:span.end]
            longest = max((e - s for s, e in hazards.runs(content, "`")), default=0)
            fence = "`" * (longest + 1)
            pad = " " if content.startswith("`") or content.endswith("`") else ""
            return (fence + pad, pad + fence)
        if span.kind in DEDICATED and options.dedicated_marks:
            tag = DEDICATED[span.kind]
            return (f"<{tag}>", f"</{tag}>")
        opener, closer = DELIMITERS[span.kind]
        touching = (span.start and plain[span.start - 1].isalnum()) or (
            span.end < len(plain) and plain[span.end].isalnum()
        )
        crossed = any(
            other is not span
            and (other.start < span.start < other.end < span.end
                 or span.start < other.start < span.end < other.end)
            for other in spans
        )
        if (touching or crossed) and opener in INTRAWORD_FALLBACK:
            if span.kind in COLLAPSES_TO:
                warnings.append(
                    f"{span.kind} drawn as {COLLAPSES_TO[span.kind]}, distinction lost"
                )
            swapped = INTRAWORD_FALLBACK[opener]
            return (swapped, swapped)
        return (opener, closer)

    marks = {id(span): delimiter_for(span) for span in spans}
    out: list[str] = []
    stack: list[Span] = []

    last_close: str = ""

    def close(span: Span) -> None:
        # Only a closing run meeting an opening run is ambiguous. Two runs that
        # open together are not: *** opens strong and emphasis, and every
        # implementation reads it that way.
        nonlocal last_close
        if span.kind == "link":
            key = refkey.get(span.start, "")
            target = expansions.get(key, "")
            if not target:
                warnings.append(f"link ref {key!r} has no expansion metanode")
            token = f"]({target})"
        else:
            token = marks[id(span)][1]
        out.append(token)
        last_close = token

    def open_(span: Span) -> None:
        nonlocal last_close
        token = "[" if span.kind == "link" else marks[id(span)][0]
        if last_close and token and last_close[-1] == token[0] and token[0] in "*~_`":
            out.append(JOINER)
        out.append(token)
        last_close = ""

    pending: list[Span] = []
    deferred = False

    def flush() -> None:
        # The joiner goes just inside the reopened span, after its delimiters.
        # Every other position breaks something: after a closing underscore run
        # it makes it intraword so it never closes, and before an opening run it
        # supplies a non-whitespace left neighbour so the run stops flanking.
        nonlocal deferred
        marks_continuation = deferred and bool(pending)
        # Code span content is verbatim, so a joiner placed inside one is text
        # rather than markup. There it goes outside the backticks instead.
        outside = any(span.kind == "chip" for span in pending)
        deferred = False
        if marks_continuation and outside:
            out.append(JOINER)
        while pending:
            span = pending.pop(0)
            open_(span)
            stack.append(span)
        if marks_continuation and not outside:
            out.append(JOINER)

    for pos in range(len(plain) + 1):
        if [s for s in stack if s.end == pos]:
            # Crossing spans have to nest here: close everything above the
            # outermost ender, close it, and queue the rest to reopen.
            cut = min(stack.index(s) for s in stack if s.end == pos)
            reopen = [s for s in stack[cut:] if s.end != pos]
            for span in reversed(stack[cut:]):
                close(span)
            del stack[cut:]
            pending.extend(reopen)
        pending[:] = [s for s in pending if s.end != pos]

        if [s for s in spans if s.start == pos]:
            flush()
            for span in [s for s in spans if s.start == pos]:
                open_(span)
                stack.append(span)

        if pos < len(plain) and pos not in suppressed:
            # A delimiter cannot open against whitespace, so a reopen landing on
            # a space waits for the next real character — and is then marked, so
            # the reader knows the two runs are one span rather than two.
            if not plain[pos].isspace():
                flush()
            elif pending:
                deferred = True
            if pos in protect:
                out.append("\\")
            out.append(plain[pos])
            last_close = ""

    flush()
    return "".join(out)


def render(doc: Document, options: Options = DEFAULT) -> tuple[str, list[str]]:
    warnings: list[str] = list(doc.warnings)
    blocks: list[tuple[bool, str, int]] = []

    def body_of(node: Node) -> str:
        # A table cell never begins a line of its own, so the block rules
        # cannot apply to it — only the inline ones.
        cell = Attributes([c for c in node.children if c.kind == "metanode"], warnings)
        return render_inline(node.text, cell.expansions, warnings, options,
                             at_line_start=False)

    def table_parts(header: Node | None, rows: list[Node]):
        """Column titles and row cells, with the leftmost cell of each being
        the node itself rather than a child of it.

        A header row that exists counts as column titles whatever it holds —
        blank ones included. Whether a table has titles at all is declared on
        the container now, so emptiness no longer has to carry that meaning.
        """
        further = [c for c in header.children if c.kind == "node"] if header else []
        titles = [] if header is None else [header] + further
        cells = [[row] + [c for c in row.children if c.kind == "node"] for row in rows]
        return titles, cells

    def html_table(caption: Node, header: Node | None, rows: list[Node]) -> str:
        titles, cells = table_parts(header, rows)

        def cell(node: Node, tag: str) -> str:
            attrs = Attributes([c for c in node.children if c.kind == "metanode"], warnings)
            keywords = keywords_of(node)
            align = (
                ' align="center"' if "$center" in keywords
                else ' align="right"' if "$right" in keywords
                else ""
            )
            inner = render_inline_html(node.text, attrs.expansions, warnings, options)
            return f"<{tag}{align}>{inner}</{tag}>"

        caption_attrs = Attributes(
            [c for c in caption.children if c.kind == "metanode"], warnings
        )
        out = [
            "<table>",
            "<caption>"
            + render_inline_html(caption.text, caption_attrs.expansions, warnings, options)
            + "</caption>",
        ]
        if titles:
            out.append("<tr>" + "".join(cell(t, "th") for t in titles) + "</tr>")
        for row in cells:
            out.append("<tr>" + "".join(cell(c, "td") for c in row) + "</tr>")
        out.append("</table>")
        return "\n".join(out)

    def table_text(header: Node | None, rows: list[Node], indent: int) -> str:
        """Column titles plus rows as a GFM table.

        GFM has no caption and no headerless form, so a MarkRight table without
        column titles gets an empty header row rather than being dropped. A row
        longer than the header keeps its extra cells here, but every GFM
        renderer discards them, so that is warned about rather than hidden.
        """
        titles, cells = table_parts(header, rows)
        width = max([len(titles)] + [len(r) for r in cells] + [1])
        if not titles:
            warnings.append("table has no column titles; emitting an empty header row")
        for row, filled in zip(rows, cells):
            if titles and len(filled) > len(titles):
                warnings.append(
                    f"row has {len(filled)} cells against {len(titles)} columns; "
                    "GFM renderers drop the surplus"
                )

        def line(values: list[str]) -> str:
            padded = values + [""] * (width - len(values))
            return " " * indent + "| " + " | ".join(padded) + " |"

        def escaped(node: Node) -> str:
            return body_of(node).replace("|", "\\|")

        rules = []
        for position in range(width):
            keywords = keywords_of(titles[position]) if position < len(titles) else set()
            rules.append(
                ":---:" if "$center" in keywords
                else "---:" if "$right" in keywords
                else "---"
            )
        out = [line([escaped(t) for t in titles]), line(rules)]
        out += [line([escaped(c) for c in row]) for row in cells]
        return "\n".join(out)

    def wrapper_for(attrs: "Attributes") -> tuple[str, str] | None:
        """HTML that wraps a node and its subtree, or None.

        Markdown has no spelling for centring or for an opaque class, so these
        are HTML the way sub, sup and details are. The rule against HTML is
        about MarkRight's own syntax, not about what the Markdown carries.
        """
        if "$centered" in attrs.keywords:
            return ('<div align="center">', "</div>")
        if "$styleclass" in attrs.keywords:
            return (f'<div class="{attrs.values.get("$styleclass", "")}">', "</div>")
        return None

    def annotate(node: Node, attrs: "Attributes", indent: int, as_item: bool,
                 emit) -> None:
        """A node's description and comments, straight after its own block.

        A description is prose about the node and is meant to be seen, so it
        renders as a paragraph carrying the marker that makes it recoverable.
        A comment is never meant to be seen, and an HTML comment is exactly
        that — its invisibility is the point rather than a shortcoming.
        """
        pad = " " * (indent + 2 if as_item else indent)
        described = attrs.description
        if described is not None:
            # Descriptions take no markup, so nothing is parsed and everything
            # that could be read as a tag is escaped.
            safe = (described.replace("&", "&amp;")
                    .replace("<", "&lt;").replace(">", "&gt;"))
            if options.descriptions_as_comments:
                emit(False, f"{pad}<!--{DESCRIPTION_MARK} {safe}-->")
            else:
                emit(False, f'{pad}<p {MARKRIGHT_ATTRIBUTE}="description">{safe}</p>')
        for comment in attrs.comments:
            emit(False, f"{pad}<!-- {comment} -->")

    def walk(node: Node, as_item: bool, indent: int, bullet: str,
             checkbox: bool = False, quote: int = 0, wrapped: bool = False) -> None:
        kids = [c for c in node.children if c.kind == "node"]
        attrs = Attributes([c for c in node.children if c.kind == "metanode"], warnings)

        # A blockquote wraps the node and everything under it. The wrapped
        # re-entry is the same node, so it must not apply the quote again.
        if "$blockquote" in attrs.keywords and not wrapped:
            quote += 1

        def emit(is_list: bool, text: str) -> None:
            if quote:
                mark = "> " * quote
                text = "\n".join(mark + line for line in text.split("\n"))
            blocks.append((is_list, text, quote))

        wrapper = None if wrapped else wrapper_for(attrs)
        if wrapper:
            emit(False, wrapper[0])
            walk(node, as_item, indent, bullet, checkbox, quote, wrapped=True)
            emit(False, wrapper[1])
            return

        if list_container(node):
            # The container is not a line. Its children are the list, and they
            # sit at this node's own indent rather than one level in — nothing
            # was emitted here for them to hang under.
            if "$ordered-list" in attrs.keywords:
                child_bullet = "1."
            else:
                child_bullet = "-"
            for kid in kids:
                walk(kid, True, indent, child_bullet,
                     "$checkbox-list" in attrs.keywords, quote)
            return

        if table_of(node) is not None:
            # The column titles are the first child, so everything after it is a
            # row — and a table declaring no titles has rows all the way down.
            header = table_header(node)
            rows = kids if header is None else kids[1:]
            # A titled table becomes an HTML table, because that is the only
            # place a real <caption> element can live — a caption tag outside a
            # table is discarded by the parser, keeping only its text. An
            # untitled one stays a pipe table, which is far easier to read.
            if node.text:
                emit(False, html_table(node, header, rows))
            else:
                emit(False, table_text(header, rows, indent))
            return

        if "$blockcode" in attrs.keywords:
            # Fenced content is verbatim: no inline markup, no children.
            language = attrs.values.get("$blockcode", "")
            pad = " " * indent
            source = [node.text] + [text for _, text, _ in node.continuations]
            fence = f"{pad}```{language}\n" + "\n".join(
                pad + line for line in source
            ) + f"\n{pad}```"
            emit(as_item, fence)
            if kids:
                warnings.append(f"{len(kids)} child node(s) under a code block, dropped")
            return

        body = render_inline(node.text, attrs.expansions, warnings, options)
        for kind, text, _ in node.continuations:
            # A hard break is a break inside one node's content, not a new
            # block. The backslash spelling survives editors that strip
            # trailing spaces, and is visible in source either way.
            joiner = "\n" if kind == "soft" else "\\\n"
            body += joiner + " " * indent + render_inline(text, attrs.expansions, warnings, options)

        # A checkbox comes either from this node's own keyword or from a parent
        # that declared the whole subtree to be one.
        if checkbox or {"$checkbox", "$checked"} & attrs.keywords:
            body = ("[x] " if "$checked" in attrs.keywords else "[ ] ") + body
            as_item = True

        # No Markdown flavour spells a disclosure widget — every variant is
        # either HTML or a tool-specific extension inert everywhere else. So
        # this is the HTML one, which GitHub, GitLab and Docusaurus all render.
        if "$definition" in attrs.keywords:
            # A term and its body. Same shape as a heading, per the keyword
            # reference, so the node is the term and its children the body.
            emit(False, f"<dl>\n<dt>{body}</dt>\n<dd>")
            for kid in kids:
                walk(kid, False, 0, "-", False, quote)
            emit(False, "</dd>\n</dl>")
            return

        folding = {"$collapsible", "$collapsed"} & attrs.keywords
        if folding:
            openness = " open" if "$collapsible" in attrs.keywords else ""
            emit(False, f"<details{openness}>\n<summary>{body}</summary>")
            for kid in kids:
                walk(kid, False, 0, "-", False, quote)
            emit(False, "</details>")
            return

        if as_item:
            if "$heading" in attrs.keywords:
                warnings.append(f"heading inside a list item, drawn as a bullet: {body!r}")
            emit(True, " " * indent + f"{bullet} {body}")
        elif "$heading" in attrs.keywords:
            if node.depth > 6:
                warnings.append(f"heading at depth {node.depth} clamped to level 6")
            emit(False, "#" * min(node.depth, 6) + " " + body)
        else:
            emit(False, body)

        annotate(node, attrs, indent, as_item, emit)

        # The list keywords govern the children, not this node.
        if "$ordered-list" in attrs.keywords:
            child_bullet, listed = "1.", True
        else:
            child_bullet = "-"
            listed = bool({"$unordered-list", "$checkbox-list"} & attrs.keywords)
        child_checkbox = "$checkbox-list" in attrs.keywords

        child_indent = indent + 2 if as_item else 0
        for kid in kids:
            # A heading carries its own level, so having children never forces
            # it into a list. Only being inside one already can do that.
            forced = listed or any(c.kind == "node" for c in kid.children)
            # A heading carries its own level and a table caption's children
            # are table structure, so neither is hierarchy needing a list.
            exempt = "$heading" in keywords_of(kid) or table_of(kid) is not None
            kid_as_item = as_item or (forced and not exempt)
            walk(kid, kid_as_item, child_indent, child_bullet, child_checkbox, quote)

    for root in doc.roots:
        walk(root, False, 0, "-")

    out = ""
    for i, (is_list, text, quote) in enumerate(blocks):
        if i:
            if is_list and blocks[i - 1][0]:
                out += "\n"
            else:
                # A blank line inside a quote still needs its markers, or the
                # quote ends at that line.
                shared = min(quote, blocks[i - 1][2])
                out += "\n" + ">" * shared + "\n"
        out += text
    return out, warnings


def transpile(source: str, options: Options = DEFAULT) -> tuple[str, list[str]]:
    return render(parse(source), options)
