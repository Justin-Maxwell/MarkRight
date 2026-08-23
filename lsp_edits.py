"""Assistive editing for MarkRight, computed from source text alone.

The companion to ``lsp_features``, and split from it along the line between
reading a document and changing one. Everything here returns edits — a span of
the source and what should replace it — and nothing here imports a protocol
library or knows what an editor is.

Why this layer exists at all is worth saying plainly: **MarkRight cannot be
typed.** The rail is Box Drawing, the markers are Box Drawing, the separators
are EM and EN spaces, and every inline delimiter is a two-element Unicode pair.
None of it is on a keyboard. A linter that reports a wrong separator is no use
to a writer who has no way to produce the right one, so the assistance is not a
convenience layer over a usable language — it is what makes the language usable
by hand at all.

That also settles where the work belongs. Every automation here is expressed as
a text edit over source, so it is testable by calling it and reusable by any
editor. What is left for a VS Code shim is only what LSP genuinely cannot say:
which keys are bound, and how the client soft-wraps a line on screen.
"""

from dataclasses import dataclass

from markright import (
    EM,
    EN,
    INLINE_PAIRS,
    KIND_OF_MARKER,
    MARK_BLANK,
    MARK_NODE,
    MARKER_OF_KIND,
    META_FORMS,
    RAIL_CONTENT,
    RAIL_OTHER,
    SEPARATORS,
    prefix_length,
)

# A continuation always rides the light rail, whatever it continues: it is not
# itself content, it is more of the line above. ``markright.emit`` writes them
# that way, and anything built here has to agree with what a round trip emits.
CONTINUATION_RAIL = RAIL_OTHER


@dataclass(frozen=True)
class Edit:
    """Replace a span of the document with text.

    A range rather than a single line, because the useful edits here cross line
    boundaries in both directions: wrapping turns one line into several, and
    unwrapping turns several back into one. Lines and columns are one-based, as
    the parser counts them; the protocol layer converts.
    """

    line: int           # one-based, inclusive
    start: int          # one-based column, inclusive
    end_line: int       # one-based, inclusive
    end: int            # one-based column, exclusive
    text: str

    @classmethod
    def whole(cls, lines: list[str], first: int, last: int, text: str) -> "Edit":
        """Replace lines ``first`` through ``last`` entirely."""
        return cls(first, 1, last, len(lines[last - 1]) + 1, text)


@dataclass(frozen=True)
class Fix:
    title: str
    edits: tuple[Edit, ...]
    code: str = ""      # the finding this answers, where it answers one


def rail_for(kind: str) -> str:
    """Heavy for content, light for everything else — the rule the parser checks
    and MR007 reports when a line breaks it."""
    return RAIL_CONTENT if kind == "node" else RAIL_OTHER


def build_line(depth: int, kind: str, text: str = "", blank: bool = False) -> str:
    """One well-formed line: rail, EM, marker, EN, text.

    The same shape ``markright.emit`` writes, because a line this produces and a
    line that survives a round trip have to be the same line — otherwise every
    assisted edit would show up as a diff the moment the document was normalised.
    """
    if blank and kind == "node" and not text:
        # The line stops at the marker; a trailing EN would be invisible
        # whitespace, and emit does not write one either.
        return rail_for(kind) * depth + EM + MARK_BLANK
    return rail_for(kind) * depth + EM + MARKER_OF_KIND[kind] + EN + text


def read_line(raw: str) -> tuple[int, str, str] | None:
    """A line back to (depth, kind, text), or None if it is not a MarkRight line.

    Tolerant in the same way the parser is — a non-canonical separator still
    reads — because the whole point of the assistance is to help with a document
    that is part-way to being right.
    """
    at = 0
    while at < len(raw) and raw[at] in (RAIL_CONTENT, RAIL_OTHER):
        at += 1
    if at == 0:
        return None
    depth = at
    if at < len(raw) and raw[at] in SEPARATORS:
        at += 1
    if at >= len(raw) or raw[at] not in KIND_OF_MARKER:
        return None
    kind = KIND_OF_MARKER[raw[at]]
    at += 1
    if at < len(raw) and raw[at] in SEPARATORS:
        at += 1
    return depth, kind, raw[at:]


# --- pressing Enter ----------------------------------------------------------


def continue_line(source: str, line: int) -> list[Edit]:
    """What should be on a line just opened by pressing Enter.

    Three behaviours, and the third is the one that matters most. Enter on a
    line that has a prefix and no text does not open another empty node — it
    outdents, exactly as pressing Enter on an empty bullet leaves a list. Without
    it there would be no way to walk back out of a subtree except by deleting
    rail glyphs one at a time.

    A line that already has content is left alone. Enter in the middle of a
    sentence is a split, not a new node, and guessing otherwise would eat text.
    """
    lines = source.split("\n")
    if not 0 < line <= len(lines) or lines[line - 1].strip():
        return []

    previous = next(
        (read_line(lines[at]) for at in range(line - 2, -1, -1) if lines[at].strip()),
        None,
    )
    if previous is None:
        return []
    depth, kind, text = previous

    # A continuation continues the line above it, so what follows it is a
    # sibling of that line rather than another continuation.
    if kind in ("soft", "hard"):
        kind = "node"

    above = next(at for at in range(line - 2, -1, -1) if lines[at].strip())

    if not text.strip():
        # The line above is an empty node the writer has just left. Step out by
        # rewriting it one level shallower, and at depth 1 clear it instead —
        # depth 0 has no spelling.
        replacement = "" if depth <= 1 else build_line(depth - 1, kind)
        return [Edit.whole(lines, above + 1, line, replacement)]

    return [Edit.whole(lines, line, line, build_line(depth, kind))]


# --- changing depth ----------------------------------------------------------


def reindent(source: str, first: int, last: int, by: int) -> list[Edit]:
    """Move a run of lines in or out by one level.

    The whole run shifts by the same amount rather than each line being clamped
    on its own, so the shape of a subtree survives being moved. A run that would
    take any line below depth 1 does not move at all — depth 0 has no spelling,
    and silently flattening part of a selection is worse than refusing it.
    """
    lines = source.split("\n")
    span = [at for at in range(first, last + 1)
            if 0 < at <= len(lines) and lines[at - 1].strip()]
    read = {at: read_line(lines[at - 1]) for at in span}
    if not span or any(read[at] is None for at in span):
        return []
    if any(read[at][0] + by < 1 for at in span):
        return []

    edits = []
    for at in span:
        depth, kind, text = read[at]
        blank = lines[at - 1].rstrip().endswith(MARK_BLANK) and not text
        edits.append(Edit.whole(lines, at, at,
                                build_line(depth + by, kind, text, blank)))
    return edits


# --- wrapping ----------------------------------------------------------------


def wrap(source: str, width: int = 80) -> list[Edit]:
    """Re-flow node text across ╰ continuation lines at a column.

    This is what ╰ is for, and the reason wrapping is a document operation here
    rather than a display setting. A soft break is convenience wrapping the
    format already understands: the text either side of one is the same node's
    text, and a round trip joins it back. So the editor does not have to fake a
    hanging indent — the document can simply say where the line broke.

    The width counts the prefix, because what a writer is trying to control is
    how far the text reaches across the screen.
    """
    lines = source.split("\n")
    edits: list[Edit] = []
    for at, raw in enumerate(lines, start=1):
        parsed = read_line(raw)
        if parsed is None:
            continue
        depth, kind, text = parsed
        if kind in ("soft", "hard") or not text.strip():
            continue
        room = width - len(build_line(depth, kind))
        if room < 1 or len(text) <= room:
            continue
        rebuilt = [build_line(depth, kind, part) if index == 0
                   else build_line(depth, "soft", part)
                   for index, part in enumerate(fold(text, room))]
        if len(rebuilt) > 1:
            edits.append(Edit.whole(lines, at, at, "\n".join(rebuilt)))
    return edits


def fold(text: str, room: int) -> list[str]:
    """Break text into runs of at most ``room`` characters, on spaces.

    A word longer than the room available is left whole and overhangs, because
    breaking inside one would change what the document says — a URL or a chip
    is not something a wrap may cut.
    """
    parts, current = [], ""
    for word in text.split(" "):
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= room:
            current += " " + word
        else:
            parts.append(current)
            current = word
    if current:
        parts.append(current)
    return parts or [text]


def unwrap(source: str) -> list[Edit]:
    """Join every soft continuation back into the line it continues.

    The inverse of ``wrap``, and needed before re-wrapping at a different width:
    folding an already-folded line at a narrower column would leave the old
    breaks in place. A hard break is left alone — it is content, not convenience.
    """
    lines = source.split("\n")
    edits: list[Edit] = []
    at = 1
    while at <= len(lines):
        parsed = read_line(lines[at - 1])
        if parsed is None or parsed[1] in ("soft", "hard"):
            at += 1
            continue
        depth, kind, text = parsed
        end = at
        joined = text
        while end < len(lines):
            following = read_line(lines[end])
            if following is None or following[1] != "soft" or following[0] != depth:
                break
            joined = joined.rstrip() + " " + following[2].lstrip()
            end += 1
        if end > at:
            edits.append(Edit.whole(lines, at, end, build_line(depth, kind, joined)))
        at = end + 1
    return edits


# --- surrounding a selection -------------------------------------------------

DELIMITERS = {kind: (opener, closer) for kind, opener, closer in INLINE_PAIRS}


def surround(text: str, kind: str) -> str:
    """Put a selection inside a delimiter pair, or take it back out.

    Toggling rather than only adding, because that is what Ctrl-B does
    everywhere else and a writer pressing it twice means undo, not nesting.
    """
    opener, closer = DELIMITERS[kind]
    if text.startswith(opener) and text.endswith(closer) and len(text) >= 2:
        return text[len(opener):-len(closer)]
    return opener + text + closer


def apply(source: str, edits: list[Edit]) -> str:
    """Apply edits to source, for testing and for chaining one pass into another.

    Applied last-first so that an earlier edit's offsets are still valid when it
    is reached. An editor does its own applying; this exists so a test can say
    what a document *becomes* rather than asserting on a list of ranges, and so
    ``rewrap`` can unwrap and then wrap without a round trip through a client.
    """
    lines = source.split("\n")
    for edit in sorted(edits, key=lambda e: (e.line, e.start), reverse=True):
        head = lines[edit.line - 1][:edit.start - 1]
        tail = lines[edit.end_line - 1][edit.end - 1:]
        lines[edit.line - 1:edit.end_line] = (head + edit.text + tail).split("\n")
    return "\n".join(lines)


def rewrap(source: str, width: int = 80) -> list[Edit]:
    """Unwrap and then wrap, which is the only honest way to change a width.

    Folding an already-folded line at a narrower column would keep every break
    the old width put there. Going back to whole lines first means the result
    depends on the width asked for and not on the width before it.
    """
    flat = apply(source, unwrap(source))
    wrapped = apply(flat, wrap(flat, width))
    if wrapped == source:
        return []
    lines = source.split("\n")
    return [Edit.whole(lines, 1, len(lines), wrapped)]


# --- quick fixes -------------------------------------------------------------

# Only the mechanical ones. A fix offered here has exactly one right answer and
# changes nothing about what the document says — it spells correctly what the
# writer already meant. Anything needing a judgement call (which sigil did you
# want, what should this empty node say) stays a diagnostic, because a quick fix
# that guesses is worse than one that is absent: it gets accepted without being
# read.
FIXABLE = {"MR001", "MR003", "MR004", "MR006", "MR007", "MR008", "MR014",
           "MR016", "MR021", "MR025"}


def header_line() -> str:
    from markright import CR, SOH, US, VERSION
    return SOH + "MarkRight" + US + VERSION + US + "boxdraw" + US + CR


def fixes(source: str, line: int, markdown_hazards: bool = False) -> list[Fix]:
    """Every fix available for the findings on one line.

    Recomputed from the linter rather than taken from a diagnostic the client
    sends back, so a fix is always answering the document as it is now. A client
    can lag a keystroke behind; a stale fix applied to moved text is a corruption.
    """
    import difflib

    from lint import KEYWORDS, lint

    lines = source.split("\n")
    raw = lines[line - 1] if 0 < line <= len(lines) else ""
    found: list[Fix] = []

    for finding in lint(source, markdown_hazards):
        if finding.line != line or finding.code not in FIXABLE:
            continue
        start, end = finding.columns(raw)
        covered = raw[start:end]
        parsed = read_line(raw)

        if finding.code == "MR001":
            found.append(Fix("Add the version header",
                             (Edit(1, 1, 1, 1, header_line() + "\n"),), finding.code))

        elif finding.code == "MR003":
            found.append(Fix("Make this a node at depth 1",
                             (Edit.whole(lines, line, line,
                                         build_line(1, "node", raw.strip())),),
                             finding.code))

        elif finding.code in ("MR004", "MR007") and parsed:
            depth, kind, text = parsed
            blank = raw.rstrip().endswith(MARK_BLANK) and not text
            weight = "heavy" if kind == "node" else "light"
            found.append(Fix(f"Use a {weight} rail throughout, to match the marker",
                             (Edit.whole(lines, line, line,
                                         build_line(depth, kind, text, blank)),),
                             finding.code))

        elif finding.code in ("MR006", "MR025"):
            # Which separator belongs here is settled by where it is: EM sits
            # between the rail and the marker, EN between the marker and the text.
            after_rail = "rail" in finding.message
            wanted = EM if after_rail else EN
            name = "EM" if after_rail else "EN"
            at = start + 1 if finding.code == "MR025" and not after_rail else start
            found.append(Fix(f"Insert the {name} separator" if finding.code == "MR025"
                             else f"Replace with the canonical {name} separator",
                             (Edit(line, at + 1, line,
                                   at + 1 if finding.code == "MR025" else end + 1,
                                   wanted),),
                             finding.code))

        elif finding.code == "MR008" and parsed and parsed[1] == "node":
            # The whole line, not just the marker: a ┅ line stops there, and
            # patching the marker alone would leave the EN behind it as
            # invisible trailing whitespace.
            found.append(Fix("Write ┅, saying the emptiness is deliberate",
                             (Edit.whole(lines, line, line,
                                         build_line(parsed[0], "node", "", True)),),
                             finding.code))

        elif finding.code == "MR021":
            marker = raw.find(MARK_BLANK)
            if marker != -1:
                found.append(Fix("Write ━, since the line carries text",
                                 (Edit(line, marker + 1, line, marker + 2, MARK_NODE),),
                                 finding.code))

        elif finding.code == "MR014":
            for guess in difflib.get_close_matches(covered, sorted(KEYWORDS), 3, 0.6):
                found.append(Fix(f"Change to {guess}",
                                 (Edit(line, start + 1, line, end + 1, guess),),
                                 finding.code))

        elif finding.code == "MR016" and parsed:
            depth, _, _ = parsed
            found.append(Fix(f"Add an expansion for {covered!r}",
                             (Edit(line, len(raw) + 1, line, len(raw) + 1,
                                   "\n" + build_line(depth + 1, "metanode",
                                                     f"⸈ {covered} ")),),
                             finding.code))
    return found


# --- formatting --------------------------------------------------------------


def canonicalise(source: str) -> list[Edit]:
    """Put every line into the spelling a round trip would give it.

    Only the parts that carry no meaning: the separators become EM and EN, and
    the rail takes the weight its marker implies. The text is never touched.
    That boundary is what makes this safe to run on save — formatting that could
    change what a document says is not formatting.
    """
    lines = source.split("\n")
    edits = []
    for at, raw in enumerate(lines, start=1):
        parsed = read_line(raw)
        if parsed is None:
            continue
        depth, kind, text = parsed
        blank = raw.rstrip().endswith(MARK_BLANK) and not text
        rebuilt = build_line(depth, kind, text, blank)
        if rebuilt != raw:
            edits.append(Edit.whole(lines, at, at, rebuilt))
    return edits


# --- completion --------------------------------------------------------------

TRIGGER = "\\"


@dataclass(frozen=True)
class Completion:
    label: str          # what the writer types after the trigger
    insert: str         # a snippet; $0 is where the cursor lands
    detail: str
    documentation: str = ""


def inline_completions() -> list[Completion]:
    """A pair per inline kind, inserted whole with the cursor between the halves.

    Both delimiters at once, never just the opener. An unpaired delimiter is
    valid MarkRight that renders as a literal, so a half-inserted pair would not
    be an error the writer gets told about — it would quietly become text.
    """
    named = {
        "bold": ("b", "Bold"), "italic": ("i", "Italic"),
        "underline": ("u", "Underline"), "highlight": ("h", "Highlight"),
        "strike": ("s", "Strikethrough"), "super": ("sup", "Superscript"),
        "sub": ("sub", "Subscript"), "chip": ("chip", "Chip"),
        "link": ("link", "Link"), "spoiler": ("spoiler", "Spoiler"),
    }
    out = []
    for kind, (opener, closer) in DELIMITERS.items():
        short, title = named.get(kind, (kind, kind.capitalize()))
        out.append(Completion(short, f"{opener}$0{closer}",
                              f"{title}  {opener}…{closer}"))
        if short != kind:
            out.append(Completion(kind, f"{opener}$0{closer}",
                                  f"{title}  {opener}…{closer}"))
    return out


def sigil_completions() -> list[Completion]:
    """The taxonomy sigils, by the name the spec gives each form."""
    return [Completion(form, f"{sigil} $0", f"{form.capitalize()}  {sigil}")
            for sigil, form in META_FORMS.items()]


def keyword_completions() -> list[Completion]:
    from lint import KEYWORDS
    from lsp_features import KEYWORD_HELP
    return [Completion(keyword.lstrip("$"), keyword,
                       f"Keyword  {keyword}", KEYWORD_HELP.get(keyword, ""))
            for keyword in sorted(KEYWORDS)]


def completions(source: str, line: int, character: int) -> list[Completion]:
    """What can be offered at a position, and what can be offered depends on it.

    The typed trigger is ASCII on purpose. Everything MarkRight is made of is
    off the keyboard, so completion is not a shortcut here — it is the input
    method, and it has to be reachable from the keys a writer actually has.
    """
    lines = source.split("\n")
    if not 0 < line <= len(lines):
        return []
    raw = lines[line - 1]
    before = raw[:character]

    if before.endswith("$") or (before.rfind("$") > before.rfind(" ") >= -1
                                and "$" in before):
        # Keywords only make sense inside an internal attribute, which is where
        # the vocabulary applies; offering them in prose would be noise.
        parsed = read_line(raw)
        if parsed and parsed[1] == "metanode":
            return keyword_completions()

    prefix = prefix_length(raw)
    if prefix and character <= prefix + 1:
        return sigil_completions()
    return inline_completions() + sigil_completions()


# --- composing a node --------------------------------------------------------


def add_reference(source: str, line: int, start: int, end: int) -> list[Edit]:
    """Turn a selection into a link, and stub the expansion it needs.

    Both halves together, because a link without an expansion is MR016 — an
    error the writer would be told about a moment later. The key is taken from
    the selected words so it reads as something, and the expansion is left with
    its target empty because that is the one part nothing can guess.
    """
    lines = source.split("\n")
    if not 0 < line <= len(lines):
        return []
    parsed = read_line(lines[line - 1])
    if parsed is None:
        return []
    depth, _, _ = parsed
    raw = lines[line - 1]
    selected = raw[start - 1:end - 1] or "text"
    key = "-".join(selected.lower().split())[:24] or "ref"
    opener, closer = DELIMITERS["link"]
    from markright import REF_SEP
    return [
        Edit(line, start, line, end, f"{opener}{selected}{REF_SEP}{key}{closer}"),
        Edit(line, len(raw) + 1, line, len(raw) + 1,
             "\n" + build_line(depth + 1, "metanode", f"⸈ {key} ")),
    ]


def add_code_block(source: str, line: int) -> list[Edit]:
    """Declare a node a fenced code block, by giving it the metanode that says so.

    A directive on a child rather than a syntax of its own — which is how every
    other rendering decision in MarkRight is spelled, so this follows the
    convention rather than inventing one for code.
    """
    lines = source.split("\n")
    if not 0 < line <= len(lines):
        return []
    parsed = read_line(lines[line - 1])
    if parsed is None:
        return []
    depth, _, _ = parsed
    at = len(lines[line - 1]) + 1
    return [Edit(line, at, line, at,
                 "\n" + build_line(depth + 1, "metanode", "⸋ $blockcode"))]
