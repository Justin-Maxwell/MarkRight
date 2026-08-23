"""GFM to MarkRight, over a real CommonMark parser.

Block structure and inline markup both come from markdown-it-py rather than from
hand-rolled regexes, so arbitrary Markdown is in scope, not only the subset this
project emits.

Two things the token stream gives that a regex reader could not:

  markup      em and strong each record which spelling produced them, so _x_ is
              distinguishable from *x* and __x__ from **x** — which is what
              carries underline and highlight through the round trip.
  nesting     containers close explicitly, so blockquotes, nested lists and
              tables need no indentation arithmetic.

Depth recovery inverts to_markdown:

    ATX heading level L            depth L
    paragraph under a heading      heading depth + 1
    list item at nesting k         its parent's depth + 1

A list keyword is recovered only where it changed the output. A bulleted leaf
can only have come from the keyword, since a bare leaf would have been a
paragraph. Where every item carries its own nested list, the keyword changed
nothing and is not restored.
"""

import re
from html import unescape

from markdown_it import MarkdownIt

from markright import (
    CLOSERS, ESCAPE, OPENERS, REF_SEP, VERSION, Document, Header, Node, emit,
)
from to_markdown import DESCRIPTION_MARK, JOINER, MARKRIGHT_ATTRIBUTE

MD = MarkdownIt("commonmark").enable(["strikethrough", "table"])

SUPERSCRIPT = "⁰¹²³⁴⁵⁶⁷⁸⁹"

BRACKETS = {
    "bold": ("⸢", "⸣"),
    "italic": ("⹙", "⹚"),
    "underline": ("⹛", "⹜"),
    "highlight": ("⸤", "⸥"),
    "strike": ("⸡", "⸠"),
    "chip": ("⸦", "⸧"),
    "super": ("⁽", "⁾"),
    "sub": ("₍", "₎"),
    "spoiler": ("⸌", "⸍"),
}

DETAILS = re.compile(r"<details\b([^>]*)>\s*(?:<summary>(.*?)</summary>)?", re.S | re.I)
DEFINITION = re.compile(r"<dl>\s*<dt>(.*?)</dt>\s*<dd>", re.S | re.I)
WRAPPER = re.compile(r"<div\s+(align|class)=\"([^\"]*)\">\s*$", re.S | re.I)
DESCRIPTION = re.compile(
    r'<p\s+' + re.escape(MARKRIGHT_ATTRIBUTE) + r'="description"\s*>(.*?)</p>', re.S | re.I)
COMMENT = re.compile(r"<!--(.*?)-->", re.S)

# Which keyword a wrapping div came from. Markdown has no spelling for either,
# so both are HTML on the Markdown side and neither is HTML in MarkRight.
WRAPPERS = {("align", "center"): "⸋ $centered"}

# Which MarkRight format a token means depends on the spelling it was written
# with, not only on the tag it produced.
KIND_OF = {
    ("em", "*"): "italic",
    ("em", "_"): "underline",
    ("strong", "**"): "bold",
    ("strong", "__"): "highlight",
    ("s", "~~"): "strike",
}

ALIGNMENT = {"center": "$center", "right": "$right"}

# Inside an HTML block Markdown does not process inline syntax, so a cell in an
# HTML table carries HTML markup and it comes back through these.
HTML_FORMATS = {
    "strong": "bold", "b": "bold",
    "em": "italic", "i": "italic",
    "u": "underline",
    "mark": "highlight",
    "s": "strike", "del": "strike", "strike": "strike",
    "code": "chip",
    "sup": "super",
    "sub": "sub",
}

TAG = re.compile(r"</?\s*([a-zA-Z][-a-zA-Z0-9]*)([^>]*)>")
ATTRIBUTE = re.compile(r'([-a-zA-Z0-9]+)\s*=\s*"([^"]*)"')

# Formats the tag alone cannot tell you, so the attribute has to say. A plain
# <i> or <b> means italic or bold; a plain <span> means nothing at all. Only
# the declaration makes any of them underline, highlight or a spoiler.
DECLARED_FORMATS = ("underline", "highlight", "spoiler")

# MarkRight's own metacharacters. One of these arriving as *content* has to be
# escaped, or the text it lands in reparses as markup — a Markdown document
# that happens to contain ⸢ and ⸣ comes back bold, and a literal ␛ swallows
# whatever follows it. Which is not hypothetical: a document about MarkRight is
# full of them, and this project's README is one.
#
# CHIP_SEP is deliberately absent. Nothing reads it yet, so escaping it would
# only make the output uglier for no gain; it joins this set the day it means
# something. REF_SEP is here because it separates a link's display text from
# its ref key, so an unescaped one inside a link would cut it in the wrong place.
METACHARACTERS = frozenset({ESCAPE, REF_SEP}) | set(OPENERS) | set(CLOSERS)


PRIVATE_USE = range(0xE000, 0xF900)


def resolve_escapes(source: str) -> tuple[str, dict[str, str]]:
    """Apply ␛ before Markdown is parsed at all.

    ␛ binds in every parser this transpiler runs, with no exception for code
    spans or fences — an exception is exactly what makes CommonMark's own
    backslash hard to reason about, where `` `\\` `` is a code span holding a
    backslash because code spans bind tighter.

    So `` `x␛` `` has no closing delimiter: the ␛ takes the backtick, one ␛
    comes off, and a bare backtick travels on as content. For markdown-it to
    see it that way the character has to be gone before it looks, so each
    escaped character is swapped for a placeholder here and swapped back once
    the token stream exists.

    Returns the rewritten source and the table that undoes it.
    """
    if ESCAPE not in source:
        return source, {}

    taken = {ord(c) for c in source if ord(c) in PRIVATE_USE}
    free = (chr(c) for c in PRIVATE_USE if c not in taken)

    out: list[str] = []
    restore: dict[str, str] = {}
    i = 0
    while i < len(source):
        if source[i] != ESCAPE:
            out.append(source[i])
            i += 1
            continue
        run = i
        while run < len(source) and source[run] == ESCAPE:
            run += 1
        # One comes off per pass; the rest are data and travel on as text.
        out.append(ESCAPE * (run - i - 1))
        if run < len(source):
            mark = next(free)
            restore[mark] = source[run]
            out.append(mark)
            run += 1
        i = run
    return "".join(out), restore


def restore_escapes(tokens: list, restore: dict[str, str]) -> None:
    """Put the escaped characters back, once markdown-it has stopped looking."""
    def undo(text: str) -> str:
        return "".join(restore.get(ch, ch) for ch in text)

    for token in tokens:
        if token.content:
            token.content = undo(token.content)
        if token.info:
            token.info = undo(token.info)
        if token.attrs:
            token.attrs = {k: undo(v) if isinstance(v, str) else v
                           for k, v in dict(token.attrs).items()}
        if token.children:
            restore_escapes(token.children, restore)


def as_content(text: str) -> str:
    """Text to MarkRight source, with every metacharacter escaped.

    Escape runs count linearly rather than pairwise — a run of N in the source
    yields N-1 as data — so N literal escapes are written with N+1, and the run
    protects whatever follows it, which therefore goes out bare.
    """
    out, i = [], 0
    while i < len(text):
        if text[i] == ESCAPE:
            run = i
            while run < len(text) and text[run] == ESCAPE:
                run += 1
            out.append(ESCAPE * (run - i + 1))
            if run < len(text):
                out.append(text[run])
                run += 1
            i = run
        elif text[i] in METACHARACTERS:
            out.append(ESCAPE + text[i])
            i += 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def format_of(tag: str, attributes: str) -> str | None:
    """Which MarkRight format an HTML element means.

    A presentational <i> or <b> carrying the data attribute is underline or
    highlight written the emphasis way; without it, it is plain italic or bold.
    """
    found = dict(ATTRIBUTE.findall(attributes or ""))
    declared = found.get(MARKRIGHT_ATTRIBUTE)
    if declared in DECLARED_FORMATS:
        return declared
    return HTML_FORMATS.get(tag.lower())


# --- inline -----------------------------------------------------------------


def segments(inline) -> list[tuple[str, list, list, set]]:
    """One inline token stream to (break kind, chars, links, joiners) per line.

    A softbreak is convenience wrapping and a hardbreak is a deliberate one, so
    they become the soft and hard continuation markers respectively. The first
    segment carries no break — it is the node's own text.
    """
    out: list[tuple[str, list, list, set]] = []
    chars: list[tuple[str, frozenset]] = []
    links: list[tuple[int, int, str]] = []
    joiners: set[int] = set()
    active: list[str] = []
    html_open: list[tuple[str, str]] = []      # (tag, kind), to match closers
    opened = "node"
    href, link_at = "", 0

    def take(text: str, extra: str = "") -> None:
        for ch in text:
            if ch == JOINER:
                # Markup, not content: it marks where a span was force-closed
                # and reopened, which is what lets two runs rejoin.
                joiners.add(len(chars))
                continue
            chars.append((ch, frozenset(active + ([extra] if extra else []))))

    for token in inline.children or []:
        if token.type == "text":
            take(token.content)
        elif token.type == "code_inline":
            take(token.content, "chip")
        elif token.type == "html_inline":
            # Markdown spells superscript, subscript, underline, highlight and
            # the spoiler with HTML, because no flavour spells them any other
            # way. Any tag that is not one of those is left as literal text.
            raw = token.content.strip()
            match = TAG.match(raw)
            if match is None:
                take(token.content)
            elif raw.startswith("</"):
                # A closing tag carries no attributes, so what it closes has to
                # come from the opener it matches — </span> on its own says
                # nothing, and a plain <span> means nothing either.
                tag = match.group(1).lower()
                index = next(
                    (i for i in range(len(html_open) - 1, -1, -1)
                     if html_open[i][0] == tag),
                    None,
                )
                if index is None:
                    take(token.content)
                else:
                    kind = html_open.pop(index)[1]
                    if kind in active:
                        active.remove(kind)
            else:
                kind = format_of(*match.groups())
                if kind is None:
                    take(token.content)
                else:
                    html_open.append((match.group(1).lower(), kind))
                    active.append(kind)
        elif token.type in ("softbreak", "hardbreak"):
            out.append((opened, chars, links, joiners))
            opened = "soft" if token.type == "softbreak" else "hard"
            chars, links, joiners = [], [], set()
        elif token.type.endswith("_open") and token.type[:-5] in ("em", "strong", "s"):
            kind = KIND_OF.get((token.type[:-5], token.markup))
            if kind:
                active.append(kind)
        elif token.type.endswith("_close") and token.type[:-6] in ("em", "strong", "s"):
            kind = KIND_OF.get((token.type[:-6], token.markup))
            if kind and kind in active:
                active.remove(kind)
        elif token.type == "link_open":
            href, link_at = dict(token.attrs or {}).get("href", ""), len(chars)
        elif token.type == "link_close":
            links.append((link_at, len(chars), href))

    out.append((opened, chars, links, joiners))
    return out


def runs_of(flags: list[bool]) -> list[tuple[int, int]]:
    runs, start = [], None
    for i, on in enumerate(flags):
        if on and start is None:
            start = i
        elif not on and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(flags)))
    return runs


def to_markright(chars, links, joiners, expansions) -> str:
    plain = "".join(ch for ch, _ in chars)

    # No guessing. Two runs of one format are the same span exactly when the
    # writer left a joiner between them; otherwise they are two spans.
    spans: list[tuple] = []
    for kind in BRACKETS:
        merged: list[list[int]] = []
        for start, end in runs_of([kind in formats for _, formats in chars]):
            if merged and any(merged[-1][1] <= at <= start for at in joiners):
                merged[-1][1] = end
            else:
                merged.append([start, end])
        spans += [(kind, s, e, None) for s, e in merged]

    for start, end, target in links:
        key = SUPERSCRIPT[len(expansions) + 1]
        expansions.append((key, target))
        spans.append(("link", start, end, key))

    opens: dict[int, list] = {}
    closes: dict[int, list] = {}
    for span in spans:
        opens.setdefault(span[1], []).append(span)
        closes.setdefault(span[2], []).append(span)

    def brackets_at(pos: int) -> list[str]:
        return [
            f"⸈{s[3]}⸊" if s[0] == "link" else BRACKETS[s[0]][1]
            for s in closes.get(pos, [])
        ] + [
            "⸉" if s[0] == "link" else BRACKETS[s[0]][0]
            for s in opens.get(pos, [])
        ]

    out: list[str] = []
    pos = 0
    while pos < len(plain):
        out += brackets_at(pos)
        if plain[pos] != ESCAPE:
            # Content, not markup: the brackets are appended above, and
            # everything here is a character the document actually contains.
            out.append(as_content(plain[pos]))
            pos += 1
            continue

        # An escape run has to go out whole: it protects the character after
        # it, so a bracket landing inside would be swallowed rather than read
        # as markup.
        run = pos
        while run < len(plain) and plain[run] == ESCAPE:
            run += 1
        after = run + 1 if run < len(plain) else run
        out.append(as_content(plain[pos:after]))

        # Nothing can be stranded here. ␛ binds before markdown-it parses, so a
        # run always takes the delimiter that follows it and the span never
        # forms — a boundary cannot land inside one. Fuzzed over 30,000 inputs
        # drawn from ␛ and every delimiter: zero reach this.
        pos = after

    out += brackets_at(len(plain))
    return "".join(out)


# --- blocks -----------------------------------------------------------------


class Builder:
    def __init__(self, dialect: str):
        self.doc = Document(Header(VERSION, dialect, ""))
        self.headings: list[Node] = []
        self.origin: dict[int, str] = {}
        self.bullets: dict[int, str] = {}
        self.checkboxes: dict[int, bool] = {}

    # -- tree helpers

    def attach(self, parent: Node | None, text: str) -> Node:
        # Everything routed through here stands for a block the author wrote, so
        # arriving empty means they wrote an empty one — ┅, not a bare ━. The
        # builder's own scaffolding is constructed directly instead, and that is
        # what keeps the two apart. inline_onto corrects this when text follows.
        node = Node(parent.depth + 1 if parent else 1, "node", text, blank=not text)
        (parent.children if parent else self.doc.roots).append(node)
        return node

    def meta(self, node: Node, text: str, form: str = "internal") -> None:
        # Metanodes sit ahead of a node's real children. Within that block the
        # canonical order is internal attributes first, then expansions.
        block = 0
        while block < len(node.children) and node.children[block].kind == "metanode":
            block += 1
        at = block
        if form in ("internal", "description"):
            at = 0
            while at < block and node.children[at].form == "internal":
                at += 1
        node.children.insert(at, Node(node.depth + 1, "metanode", text, form))

    def reparent(self, node: Node, parent: Node) -> None:
        shift = parent.depth + 1 - node.depth
        if not shift:
            return

        def apply(n: Node) -> None:
            n.depth += shift
            for child in n.children:
                apply(child)

        apply(node)

    def inline_onto(self, node: Node, inline) -> None:
        """Fill a node's text and continuations from one inline token."""
        expansions: list[tuple[str, str]] = []
        for index, (opened, chars, links, joiners) in enumerate(segments(inline)):
            text = to_markright(chars, links, joiners, expansions)
            if index == 0:
                node.text = text
            else:
                node.continuations.append((opened, text, 0))
        # Continuations are their own lines; they do not fill this one. A code
        # block opening on a blank line is the clearest case — that first line
        # is deliberately empty and the rest follows it.
        node.blank = not node.text
        for key, target in expansions:
            self.meta(node, f"⸈{key} {target}", "expansion")

    # -- token walking

    def blocks(self, tokens: list, index: int, parent: Node | None,
               in_item: bool = False) -> int:
        """Consume sibling blocks until the enclosing container's close token."""
        while index < len(tokens):
            if tokens[index].nesting == -1:
                return index
            index = self.block(tokens, index, parent, in_item)
        return index

    def block(self, tokens: list, index: int, parent: Node | None,
              in_item: bool = False) -> int:
        token = tokens[index]
        host = parent if parent is not None else (
            self.headings[-1] if self.headings else None
        )

        if token.type == "heading_open":
            level = int(token.tag[1])
            del self.headings[level - 1:]
            above = self.headings[-1] if self.headings else None
            node = Node(level, "node", "")
            (above.children if above else self.doc.roots).append(node)
            self.inline_onto(node, tokens[index + 1])
            self.meta(node, "⸋ $heading")
            self.origin[id(node)] = "block"
            self.headings.append(node)
            return index + 3

        if token.type == "paragraph_open":
            node = self.attach(host, "")
            self.inline_onto(node, tokens[index + 1])
            self.origin[id(node)] = "item" if in_item else "block"
            return index + 3

        if token.type in ("fence", "code_block"):
            lines = token.content.rstrip("\n").split("\n")
            node = self.attach(host, lines[0] if lines else "")
            for line in lines[1:]:
                node.continuations.append(("hard", line, 0))
            language = (token.info or "").strip().split(" ")[0]
            self.meta(node, "⸋ $blockcode" + (f"={language}" if language else ""))
            self.origin[id(node)] = "item" if in_item else "block"
            return index + 1

        if token.type == "blockquote_open":
            siblings = host.children if host else self.doc.roots
            before = len(siblings)
            index = self.blocks(tokens, index + 1, host, in_item)
            fresh = [n for n in siblings[before:] if n.kind == "node"]
            if fresh:
                # The quote's first block carries the keyword; anything further
                # inside it becomes that block's subtree, since the keyword
                # covers the node and everything under it.
                self.meta(fresh[0], "⸋ $blockquote")
                for extra in fresh[1:]:
                    siblings.remove(extra)
                    self.reparent(extra, fresh[0])
                    fresh[0].children.append(extra)
            return index + 1

        if token.type in ("bullet_list_open", "ordered_list_open"):
            if host is None:
                # A list is explicit hierarchy, so it needs a level of its own —
                # otherwise its items land as roots, indistinguishable from
                # paragraphs, and the bullets are gone for good. The container
                # has nowhere to hang a title because a Markdown list has none,
                # so it is blank on purpose: ┅, exactly as an untitled table's
                # container is. This is the only shape restore_keywords can put
                # a list keyword on, since the keyword describes the container
                # rather than any one item.
                host = Node(1, "node", "", blank=True)
                self.doc.roots.append(host)
                self.origin[id(host)] = "list"
            self.bullets[id(host)] = "1." if token.type.startswith("ordered") else "-"
            index += 1
            while index < len(tokens) and tokens[index].type == "list_item_open":
                index = self.list_item(tokens, index, host)
            return index + 1

        if token.type == "table_open":
            return self.table(tokens, index, host)

        if token.type == "html_block":
            body = token.content.strip()
            annotation = self.annotation(body, host)
            if annotation:
                return index + 1
            if body.lower().startswith("<table"):
                self.html_table(body, host, in_item)
                return index + 1
            if DETAILS.match(body):
                return self.html_container(tokens, index, host, in_item, "details")
            if DEFINITION.match(body):
                return self.html_container(tokens, index, host, in_item, "definition")
            if WRAPPER.match(body):
                return self.html_container(tokens, index, host, in_item, "wrapper")

        # Anything with no MarkRight form is skipped rather than guessed at —
        # but said, because dropping a block silently is how a document quietly
        # loses content. Thematic rules are ruled unsupported in the spec; raw
        # HTML has no passthrough by design.
        self.doc.warnings.append(
            f"dropped {token.type} at line {token.map[0] + 1 if token.map else '?'}, "
            "no MarkRight form"
        )
        if token.nesting == 1:
            return self.blocks(tokens, index + 1, parent, in_item) + 1
        return index + 1

    def list_item(self, tokens: list, index: int, host: Node | None) -> int:
        node = self.attach(host, "")
        self.origin[id(node)] = "item"
        index = self.blocks(tokens, index + 1, node, in_item=True)

        # markdown-it puts an item's own text in its first paragraph, so that
        # paragraph is lifted onto the item rather than left as a child of it.
        first = next((c for c in node.children if c.kind == "node"), None)
        if first is not None and not node.text:
            node.text = first.text
            node.continuations = first.continuations
            node.blank = first.blank
            node.children.remove(first)
            for grandchild in list(first.children):
                first.children.remove(grandchild)
                self.reparent(grandchild, node)
                node.children.append(grandchild)
            for meta in [c for c in first.children if c.kind == "metanode"]:
                self.meta(node, meta.text, meta.form or "internal")

        checked = self.task_state(node)
        if checked is not None:
            self.checkboxes[id(node)] = checked
        return index + 1

    def html_container(self, tokens: list, index: int, host: Node | None,
                       in_item: bool, kind: str) -> int:
        """An HTML container to the keyword that produced it.

        Markdown has no syntax for a disclosure widget, a definition list, or
        centring, so HTML is what every flavour that supports them actually
        uses. Blocks up to the closing tag become the node's children.
        """
        body = tokens[index].content.strip()
        text, closer = "", "</div>"

        if kind == "details":
            match = DETAILS.match(body)
            text = (match.group(2) or "").strip()
            # open means shown by default, which is the bare collapsible form;
            # its absence means it starts closed.
            keyword = "⸋ $collapsible" if "open" in match.group(1) else "⸋ $collapsed"
            closer = "</details>"
        elif kind == "definition":
            match = DEFINITION.match(body)
            text, keyword, closer = match.group(1).strip(), "⸋ $definition", "</dl>"
        else:
            attribute, value = WRAPPER.match(body).groups()
            keyword = WRAPPERS.get((attribute.lower(), value.lower()))
            if keyword is None:
                keyword = f"⸋ $styleclass={value}" if attribute.lower() == "class" else None
            if keyword is None:
                self.doc.warnings.append(f"dropped <div {attribute}={value!r}>, no keyword")
                return index + 1

        node = self.attach(host, text)
        self.origin[id(node)] = "item" if in_item else "block"
        self.meta(node, keyword)

        index += 1
        while index < len(tokens):
            token = tokens[index]
            if token.type == "html_block" and closer in token.content.lower():
                index += 1
                break
            if token.nesting == -1:
                break
            index = self.block(tokens, index, node)

        if kind == "wrapper":
            # A wrapping div carries no text of its own, so the node it wraps
            # arrived as its first child. Lift it, or the wrapper reads as an
            # empty node with the wrapped block hanging beneath it.
            self.lift_first_child(node)
        return index

    def lift_first_child(self, node: Node) -> None:
        first = next((c for c in node.children if c.kind == "node"), None)
        if first is None or node.text:
            return
        node.text = first.text
        node.continuations = first.continuations
        node.blank = first.blank
        node.children.remove(first)
        for grandchild in list(first.children):
            first.children.remove(grandchild)
            self.reparent(grandchild, node)
            node.children.append(grandchild)

    def annotation(self, body: str, host: Node | None) -> bool:
        """A description or a comment, attached to the block it follows.

        Both are metadata about a node rather than content of their own, so
        they become metanodes on the preceding sibling rather than nodes.

        With no preceding sibling the host itself is what they annotate. That
        is the ordinary case for a heading: its description is emitted directly
        beneath it, so at the point the annotation arrives the heading has no
        node children for it to attach to, and looking only at the children
        dropped it.
        """
        siblings = host.children if host else self.doc.roots
        owner = next((n for n in reversed(siblings) if n.kind == "node"), None)
        if owner is None:
            owner = host
        if owner is None:
            return False

        described = DESCRIPTION.match(body)
        if described:
            self.meta(owner, f"⸆ {unescape(described.group(1)).strip()}", "description")
            return True

        comment = COMMENT.match(body)
        if comment:
            text = comment.group(1).strip()
            if text.startswith(DESCRIPTION_MARK):
                # A suppressed description, marked so it stays distinguishable
                # from a comment that is only ever a comment.
                text = text[len(DESCRIPTION_MARK):].strip()
                self.meta(owner, f"⸆ {unescape(text)}", "description")
            else:
                self.meta(owner, f"⸲ {unescape(text)}", "comment")
            return True
        return False

    def html_table(self, source: str, host: Node | None, in_item: bool) -> None:
        """An HTML table to the same shape a pipe table produces.

        Parsed with html5lib rather than by regex, so the tree-construction
        rules a browser follows are the ones applied here — a hand-written table
        with an implied tbody or an unclosed row lands the same way it renders.
        """
        import html5lib

        document = html5lib.parse(source, namespaceHTMLElements=False)
        table = next(document.iter("table"), None)
        if table is None:
            self.doc.warnings.append("html table did not parse; dropped")
            return

        depth = host.depth + 1 if host else 1
        caption_element = next(table.iter("caption"), None)
        caption_text = (self.from_html(caption_element)
                        if caption_element is not None else "")
        caption = Node(depth, "node", caption_text, blank=not caption_text)
        (host.children if host else self.doc.roots).append(caption)
        self.origin[id(caption)] = "item" if in_item else "block"

        header: Node | None = None
        for row in table.iter("tr"):
            cells = [c for c in row if c.tag in ("th", "td")]
            if not cells:
                continue
            heading = cells[0].tag == "th"
            if heading and header is not None:
                continue                       # a second header row is not a shape we make
            # The leftmost cell is the row itself, matching the pipe form.
            leading = self.from_html(cells[0])
            first = Node(depth + 1, "node", leading, blank=not leading)
            caption.children.append(first)
            if heading:
                header = first
            for cell in cells[1:]:
                text = self.from_html(cell)
                first.children.append(
                    Node(depth + 2, "node", text, blank=not text)
                )
            if heading:
                # Read the titles before annotating any of them: self.meta puts
                # metanodes among the children, so a list taken afterwards would
                # have to know how many to skip.
                titles = [first] + [c for c in first.children if c.kind == "node"]
                for title, cell in zip(titles, cells):
                    align = (cell.get("align") or "").lower()
                    if align in ALIGNMENT:
                        self.meta(title, f"⸋ {ALIGNMENT[align]}")

        # The column titles are the first child, so a header row appearing after
        # a data row has to be moved rather than left where it was written.
        if header is not None and caption.children[:1] != [header]:
            caption.children.remove(header)
            caption.children.insert(0, header)
        self.meta(caption, "⸋ $table" if header is not None else "⸋ $table=headerless")

    def from_html(self, element) -> str:
        """One HTML element's content to MarkRight inline markup."""
        chars: list[tuple[str, frozenset]] = []
        links: list[tuple[int, int, str]] = []

        def walk(node, active: frozenset) -> None:
            declared = node.get(MARKRIGHT_ATTRIBUTE)
            kind = (declared if declared in DECLARED_FORMATS
                    else HTML_FORMATS.get(node.tag))
            here = active | {kind} if kind else active
            start = len(chars)
            for ch in node.text or "":
                chars.append((ch, here))
            for child in node:
                walk(child, here)
            if node.tag == "a":
                links.append((start, len(chars), node.get("href", "")))
            for ch in node.tail or "":
                chars.append((ch, active))

        for ch in element.text or "":
            chars.append((ch, frozenset()))
        for child in element:
            walk(child, frozenset())
        return to_markright(chars, links, set(), [])

    def task_state(self, node: Node) -> bool | None:
        for marker, state in (("[ ]", False), ("[x]", True), ("[X]", True)):
            # An unlabelled box is the whole of the text, with no space after
            # it to separate a label that was never written. Matching only the
            # spaced form left it as the literal text "[ ]" — a checkbox that
            # was not one, rather than a checkbox with nothing to say.
            if node.text == marker or node.text.startswith(marker + " "):
                node.text = node.text[len(marker) + 1:]
                node.blank = not node.text
                return state
        return None

    def table(self, tokens: list, index: int, host: Node | None) -> int:
        """A GFM table to a container node marked $table, holding a row of
        column titles and then one node per data row.

        A pipe table carries no title. A titled table is written as an HTML
        table, since a <caption> element outside a <table> is discarded by the
        parser, keeping only its text.
        """
        siblings = host.children if host else self.doc.roots
        depth = host.depth + 1 if host else 1

        # A pipe table has no caption, so the container is blank on purpose —
        # and no preceding paragraph is claimed for one.
        caption = Node(depth, "node", "", blank=True)
        siblings.append(caption)
        self.origin[id(caption)] = "block"
        self.meta(caption, "⸋ $table")

        # GFM requires a header row, so the first child is always the titles.
        header = Node(depth + 1, "node", "")
        caption.children.append(header)

        index += 1
        row: Node | None = None
        column = 0
        while index < len(tokens) and tokens[index].type != "table_close":
            token = tokens[index]
            if token.type == "tr_open":
                row, column = None, 0
            elif token.type in ("th_open", "td_open"):
                heading = token.type == "th_open"
                # The leftmost cell is the row itself, not a child of it, and
                # the header row is no different — neither needs an empty node
                # to hang from.
                if column == 0:
                    if heading:
                        cell = header
                    else:
                        cell = row = Node(depth + 1, "node", "")
                        caption.children.append(row)
                else:
                    parent = header if heading else row
                    cell = Node(parent.depth + 1, "node", "")
                    parent.children.append(cell)
                # inline_onto marks an empty cell ┅, header cells included: a
                # blank column title is now just a blank cell, with nothing
                # structural resting on its emptiness.
                self.inline_onto(cell, tokens[index + 1])
                # Alignment belongs to the column, and markdown-it repeats the
                # style on every cell in it. Only the column title keeps it.
                if heading:
                    style = dict(token.attrs or {}).get("style", "").replace(" ", "")
                    for name, keyword in ALIGNMENT.items():
                        if f"text-align:{name}" in style:
                            self.meta(cell, f"⸋ {keyword}")
                column += 1
                index += 2
            index += 1
        return index + 1

    # -- post-pass

    def restore_keywords(self, node: Node) -> None:
        kids = [c for c in node.children if c.kind == "node"]
        listed = [k for k in kids if self.origin.get(id(k)) == "item"]
        tasks = [k for k in listed if id(k) in self.checkboxes]
        wholesale = bool(tasks) and len(tasks) == len(listed)

        if wholesale:
            # Recoverable even on a node that is itself a list item: being
            # inside a list makes a child a bullet, never a checkbox.
            self.meta(node, "⸋ $checkbox-list")
        elif (listed and len(listed) == len(kids)
              and self.origin.get(id(node)) != "item"):
            # Only where every child is a list item. A parent holding both
            # list items and ordinary blocks cannot say so — the keyword
            # covers the whole subtree — and inferring it would turn those
            # ordinary blocks into bullets on the way out.
            bullet = self.bullets.get(id(node), "-")
            # Only a leaf that would otherwise have been a paragraph proves the
            # keyword. A checkbox is bulleted by its own keyword, so it proves
            # nothing about its parent.
            leaf = any(
                id(k) not in self.checkboxes
                and not any(self.origin.get(id(g)) == "item" for g in k.children)
                for k in listed
            )
            # A container built for a list has no purpose but to be one, so the
            # keyword cannot over-apply and is always written. The leaf test is
            # for a node that has content of its own: there the keyword governs
            # a subtree that was going to be a list regardless, and saying so
            # again would claim the author asked for something they did not.
            container = self.origin.get(id(node)) == "list"
            if bullet == "1.":
                self.meta(node, "⸋ $ordered-list")     # ordered always survives
            elif leaf or container:
                self.meta(node, "⸋ $unordered-list")

        for kid in listed:
            if id(kid) not in self.checkboxes:
                continue
            if self.checkboxes[id(kid)]:
                self.meta(kid, "⸋ $checked")
            elif not wholesale:
                self.meta(kid, "⸋ $checkbox")

        for kid in kids:
            self.restore_keywords(kid)


def parse_markdown(source: str, dialect: str = "boxdraw") -> Document:
    builder = Builder(dialect)
    text, restore = resolve_escapes(source)
    tokens = MD.parse(text)
    if restore:
        restore_escapes(tokens, restore)
    builder.blocks(tokens, 0, None)
    for root in builder.doc.roots:
        builder.restore_keywords(root)
    return builder.doc


def transpile(markdown: str, dialect: str = "boxdraw") -> str:
    return emit(parse_markdown(markdown, dialect))
