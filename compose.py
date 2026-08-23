"""Generate the MarkRight block of a ~/.XCompose file.

Compose sequences are the other half of the input problem the language server
solves. The server helps inside an editor that speaks LSP; a compose key helps
everywhere else — a shell, a browser, a chat window, Tana. Neither covers the
other's ground, so both exist.

Generated rather than hand-written, for the reason the hand-written block shows.
Its inline pairs are still exactly right, because the delimiters have not moved
since; its line markers bind ◡ ◉ ◎ ◶ ◵, a marker set two schemes out of date, and
its comment describes the separator rule the spec had before separators became
mandatory. Nothing announced either drift, because a text file cannot be told
that a table it was copied from has changed. Emitting it from ``markright`` means
the drift is not detected, it is impossible.

The key vocabulary is kept from the hand-written block, which chose it well:
``[]`` leads a paired atom, ``]`` leads a line prefix, and the role letters are
the ones already in the fingers. What changed is what those keys emit.

The generated file is committed as ``markright.XCompose`` and is the artefact to
use — a compose file is a format in its own right, and shipping only a program
that can print one would make every reader run it before they could read it.
Include it from your own file rather than copying it, so a change arrives with a
pull:

    include "%H/path/to/MarkRight/markright.XCompose"

Committing it does not make it a second source of truth, because a test asserts
it is exactly what this module produces. Generation is not what prevents drift —
checking is. The block this replaces drifted because nothing compared it to
anything, not because a person wrote it.

Check the result with ``xkbcli compile-compose --file ~/.XCompose``, which
reports a sequence shadowed by a shorter one — the failure this file is most
prone to and the one that is silent at the keyboard.
"""

from markright import (
    CR,
    EM,
    EN,
    ESCAPE,
    INLINE_PAIRS,
    MARK_BLANK,
    MARKER_OF_KIND,
    RAIL_CONTENT,
    RAIL_OTHER,
    SOH,
    US,
    VERSION,
    CHIP_SEP,
    REF_SEP,
)

# Multi_key is the compose key itself. `[]` opens a paired atom, `]` a line
# prefix — one bracket for a thing that surrounds text, two for a thing that
# begins a line.
PAIR_LEAD = ("Multi_key", "bracketleft", "bracketright")
LINE_LEAD = ("Multi_key", "bracketright")

# The role letters from the hand-written block, unchanged. A key that is already
# in the fingers is worth more than a key that is easier to justify.
PAIR_KEYS = {
    "bold": "b",
    "italic": "i",
    "underline": "u",
    "highlight": "h",
    "strike": "X",
    "chip": "grave",
    "link": "r",
    "spoiler": "exclam",
    "super": "asciicircum",
    "sub": "underscore",
}

# A pair that is really a triple: both are two-part constructs, and typing the
# separator by hand afterwards is the step worth removing.
INFIXES = {"chip": CHIP_SEP, "link": REF_SEP}

# Line prefixes. A metanode almost always carries a sigil, so the sigil forms get
# the short keys and bare `m` stays for the rare metanode without one.
#
# `l` and `p` are the hand-written block's keys, kept: LINE-BREAK and PARAGRAPH
# continuation. A hard break is a paragraph break, so `p` is └; a soft break is
# a soft line break, so `l` is ╰.
#
# The two are described here by what they mean, not by what any one target makes
# of them. MarkRight is semantic: how a break reaches Markdown, or HTML, is the
# transpiler's business and can differ per target without either marker changing
# meaning. A soft break is the easy one, carrying no semantic weight at all —
# it says only that the source line ended here, for convenience.
LINE_KEYS = [
    ("n", "node", "", "node"),
    ("b", "node", "", "blank node"),
    ("m", "metanode", "", "metanode, no sigil"),
    ("i", "metanode", "⸋", "metanode, internal attribute"),
    ("e", "metanode", "⸖", "metanode, external attribute"),
    ("r", "metanode", "⸈", "metanode, expansion"),
    ("c", "metanode", "⸲", "metanode, comment"),
    ("d", "metanode", "⸆", "metanode, description"),
    ("l", "soft", "", "soft break, a soft line break"),
    ("p", "hard", "", "hard break, a paragraph break"),
]

# One bracket per level. Two is the common case and three is where hand-counting
# starts to cost more than it saves; past that, the editor is the better tool.
DEPTHS = (1, 2, 3)


def line_prefix(depth: int, kind: str, sigil: str = "", blank: bool = False) -> str:
    """The opening of a line, as far as a compose key can usefully take it.

    Both separators are included because both are mandatory — the EM after the
    rail run and the EN after the marker. The hand-written block emitted only the
    EN and called the rule optional, which was true of the spec it was written
    against and is now an error the linter reports as MR025.
    """
    rail = RAIL_CONTENT if kind == "node" else RAIL_OTHER
    if blank:
        # A blank line stops at the marker; there is no text for an EN to
        # separate, and a trailing one would be invisible whitespace.
        return rail * depth + EM + MARK_BLANK
    return rail * depth + EM + MARKER_OF_KIND[kind] + EN + sigil


def sequence(keys: tuple[str, ...]) -> str:
    return " ".join(f"<{key}>" for key in keys)


def line_rules() -> list[tuple[int, str, str, str, str]]:
    """Which (depth, key, kind, sigil, label) line prefixes are worth binding.

    Kept apart from ``rules`` so the one rule about which combinations exist has
    a single home — the block and anything checking the block ask the same
    function, rather than each carrying its own copy of the condition.
    """
    out = []
    for depth in DEPTHS:
        for key, kind, sigil, label in LINE_KEYS:
            # A metanode at depth 1 annotates nothing — there is no line above
            # it to be metadata about — and the linter reports it as MR011, an
            # error. Binding a key that can only ever produce one would be
            # offering the writer a way to be wrong faster.
            if kind == "metanode" and depth == 1:
                continue
            out.append((depth, key, kind, sigil, label))
    return out


def rule(section: str, keys: tuple[str, ...], emits: str,
         comment: str) -> tuple[str, str, str, str]:
    return section, sequence(keys), emits, comment


def rules() -> list[tuple[str, str, str, str]]:
    """Every binding, as (section, sequence, emitted text, comment)."""
    out = []
    for kind, opener, closer in INLINE_PAIRS:
        infix = INFIXES.get(kind, "")
        out.append(rule(
            "Paired atoms — []x wraps the text you are about to type",
            PAIR_LEAD + (PAIR_KEYS[kind],),
            opener + infix + closer,
            f"{kind} pair" + (" and its separator" if infix else ""),
        ))

    for depth, key, kind, sigil, label in line_rules():
        brackets = ("bracketright",) * (depth - 1)
        out.append(rule(
            f"Line prefixes, depth {depth} — {']' * depth}x",
            LINE_LEAD + brackets + (key,),
            line_prefix(depth, kind, sigil, blank=(key == "b")),
            label,
        ))

    singles = "Singletons"
    out.append(rule(singles, LINE_LEAD + ("v",),
                    SOH + "MarkRight" + US + VERSION + US + "boxdraw" + US + CR,
                    "version header, whole"))
    out.append(rule(singles, LINE_LEAD + ("backslash",), ESCAPE,
                    "escape, marking the next character literal"))
    return out


def conflicts(found: list[tuple[str, str, str]]) -> list[str]:
    """Sequences that cannot all fire, which is the failure this file invites.

    A compose sequence that is a proper prefix of another shadows it: the shorter
    one completes first and the longer can never be reached. Nothing about typing
    it looks wrong, so it has to be caught here rather than at the keyboard.
    """
    keys = [sequence for _, sequence, _, _ in found]
    problems = [f"duplicate sequence: {key}"
                for key in keys if keys.count(key) > 1]
    for key in keys:
        for other in keys:
            if other != key and other.startswith(key + " "):
                problems.append(f"{key} shadows {other}")
    return sorted(set(problems))


def block() -> str:
    found = rules()
    broken = conflicts(found)
    if broken:
        raise ValueError("conflicting compose sequences:\n  " + "\n  ".join(broken))

    width = max(len(sequence) for _, sequence, _, _ in found)
    lines = [
        "# --- MarkRight " + "-" * 55,
        f"# MarkRight {VERSION} compose sequences.  Include this file from your own:",
        "#",
        '#     include "%H/path/to/MarkRight/markright.XCompose"',
        "#",
        "# []x surrounds text with a pair.  ]x opens a line, one ] per depth level.",
        "# Every line prefix carries both mandatory separators, EM after the rail",
        "# run and EN after the marker — both of them invisible in this file, which",
        "# is one reason it is generated rather than typed.",
        "#",
        "# Generated by compose.py from markright.py.  Do not edit by hand: a test",
        "# asserts this file is what the generator produces, so an edit here is",
        "# reported as a difference rather than silently kept.",
        "",
    ]
    section = None
    for heading, sequence_text, emits, comment in found:
        if heading != section:
            section = heading
            lines += ["", f"# {heading}"]
        lines.append(f"{sequence_text:<{width}} : \"{emits}\"\t# {comment}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(block(), end="")
