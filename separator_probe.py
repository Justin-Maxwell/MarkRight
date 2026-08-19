"""Generate a Markdown document that tests separator candidates in real renderers.

The writer has to break a delimiter run when a crossing forces it to close and
reopen — otherwise `***` meets `*` and becomes `****`, which nothing parses.
Which character can sit in that join is a question about Markdown parsers, not
about Unicode, so this emits a document to paste into GitHub, Tana, pandoc, a
browser preview, or anywhere else that renders Markdown.

Every line below should render as: **ab** bold, with **b** also italic, and
**c** italic — with no visible gap anywhere and the letters reading "abc".
A separator fails if it shows a gap, shows a literal asterisk, or drops the
emphasis entirely.
"""

import unicodedata as ud

CANDIDATES = [
    (0x2060, "WORD JOINER"),
    (0x200D, "ZERO WIDTH JOINER"),
    (0x200B, "ZERO WIDTH SPACE"),
    (0xFEFF, "ZERO WIDTH NO-BREAK SPACE"),
    (0x2061, "FUNCTION APPLICATION"),
    (0x2009, "THIN SPACE"),
    (0x200A, "HAIR SPACE"),
    (0x202F, "NARROW NO-BREAK SPACE"),
    (0x0020, "SPACE"),
]

# ⸢a⹙b⸣c⹚ — bold over "ab", italic over "bc", crossing with no space at the join.
TIGHT = "**a*b***{sep}*c*"

# ⸢a b⹙c d⸣ e f⹚ — the same crossing where content already supplies a space.
SPACED = "**a b *c d***{sep}*e f*"


def main() -> None:
    out = ["# MarkRight separator probe", ""]
    out.append("Each row should read **abc** with no gap: `ab` bold, `b` also italic,")
    out.append("`c` italic. A gap, a stray asterisk, or lost emphasis means the")
    out.append("separator does not survive that renderer.")
    out.append("")
    out.append("## Tight crossing — no space at the join")
    out.append("")
    out.append("| separator | codepoint | result |")
    out.append("|---|---|---|")
    for code, name in CANDIDATES:
        out.append(f"| {name} | `U+{code:04X}` | {TIGHT.format(sep=chr(code))} |")

    out.append("")
    out.append("## Control — the same crossing with content whitespace at the join")
    out.append("")
    out.append("Should read *a b c d e f*, `a b c d` bold, `c d e f` italic.")
    out.append("")
    out.append("| separator | codepoint | result |")
    out.append("|---|---|---|")
    for code, name in CANDIDATES:
        out.append(f"| {name} | `U+{code:04X}` | {SPACED.format(sep=chr(code))} |")

    out.append("")
    out.append("## Control — no separator at all")
    out.append("")
    out.append("Expected to fail. This is the defect the separator exists to fix.")
    out.append("")
    out.append(f"- tight: {TIGHT.format(sep='')}")
    out.append(f"- spaced: {SPACED.format(sep='')}")

    out.append("")
    out.append("## Properties")
    out.append("")
    out.append("| separator | codepoint | category | zero width | NFKC |")
    out.append("|---|---|---|---|---|")
    for code, name in CANDIDATES:
        ch = chr(code)
        folded = ud.normalize("NFKC", ch)
        nfkc = "stable" if folded == ch else f"folds to U+{ord(folded):04X}"
        out.append(
            f"| {name} | `U+{code:04X}` | {ud.category(ch)} | "
            f"{'no' if ud.category(ch) == 'Zs' else 'yes'} | {nfkc} |"
        )

    text = "\n".join(out) + "\n"
    with open("separator-probe.md", "w", encoding="utf-8") as handle:
        handle.write(text)
    print(text)


if __name__ == "__main__":
    main()
