"""Generate a side-by-side preview: MarkRight source, the Markdown it becomes,
and that Markdown rendered.

The middle column is the one to judge. It shows the emitted Markdown as a human
would meet it in an editor, with the word joiner made visible as a marker —
because an invisible character in source is exactly the hazard worth seeing
before agreeing to it.
"""

import html

from markright import (
    CR, EM, EN, MARK_BLANK, MARKER_OF_KIND, RAIL_CONTENT, RAIL_OTHER, SOH, US,
    VERSION,
)
from to_markdown import JOINER
from to_markdown import transpile as mr_to_md

EXAMPLES = [
    ("Four emphases", [
        (1, "node", "⸢bold⸣ then ⹙italic⹚ then ⹛underline⹜ then ⸤highlight⸥"),
    ]),
    ("Strike, code, link", [
        (1, "node", "See ⸉the guide⸈¹⸊ or run ⸦make test⸧, ⸡not this⸠."),
        (2, "metanode", "⸈¹ https://example.com/guide"),
    ]),
    ("Crossing spans, spaced", [
        (1, "node", "Risk is ⸢contained to ⹙the EU⸣ tier only⹚."),
    ]),
    ("Crossing spans, tight — the joiner case", [
        (1, "node", "⸢ab⹙cd⸣ef⹚"),
    ]),
    ("Underline crossing bold", [
        (1, "node", "⹛under ⸢both⹜ bold⸣"),
    ]),
    ("Keywords Markdown spells with HTML", [
        (1, "node", "Water is H₍2₎O, and x⁽2⁾ is x squared"),
        (1, "node", "Show the working"),
        (2, "metanode", "⸋ $collapsed"),
        (2, "node", "Hidden until the reader opens it."),
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $definition"),
        (2, "node", "A small gadget of unspecified purpose."),
        (1, "node", "Centred, and its child"),
        (2, "metanode", "⸋ $centered"),
        (2, "node", "Also centred."),
    ]),
    # $table sits on the container. The leftmost cell is the row, not a child of
    # it, and the column titles are the first child — so a table holds no
    # unmarked empty nodes at all.
    ("A titled table — becomes HTML, so a real <caption> can exist", [
        (1, "node", "Quarterly results by region"),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Region"),
        (3, "node", "Revenue"),
        (4, "metanode", "⸋ $right"),
        (3, "node", "Change"),
        (4, "metanode", "⸋ $center"),
        (3, "node", "Notes"),
        (2, "node", "⸢EU⸣"),
        (3, "node", "1.24M"),
        (3, "node", "+8%"),
        (3, "node", "⹙Ahead of plan⹚, see ⸉the breakdown⸈¹⸊"),
        (4, "metanode", "⸈¹ https://example.com/eu"),
        (2, "node", "⸢US⸣"),
        (3, "node", "3.41M"),
        (3, "node", "+2%"),
        (3, "node", "Flat since ⸦Q2⸧"),
        (2, "node", "⸢APAC⸣"),
        (3, "node", "0.87M"),
        (3, "node", "−4%"),
        (3, "node", "⸡Recovering⸠ — ⸤under review⸥"),
        (2, "node", "⸢LATAM⸣"),
        (3, "node", "0.19M"),
        (3, "node", "+31%"),
        (3, "node", "⹛New market⹜, first full quarter"),
    ]),
    ("An untitled table — stays a pipe table", [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Key"),
        (3, "node", "Value"),
        (3, "node", "Default"),
        (2, "node", "host"),
        (3, "node", "phenom"),
        (3, "node", "localhost"),
        (2, "node", "port"),
        (3, "node", "8262"),
        (3, "node", "8080"),
        (2, "node", "scheme"),
        (3, "node", "https"),
        (3, "node", "http"),
    ]),
    # The borderless layout: three column titles the author left empty, which is
    # what the README uses. Three rather than two shows the ones beyond the
    # first are handled alike.
    ("A borderless table — every column title blank on purpose", [
        (1, "blank", ""),
        (2, "metanode", "⸋ $table"),
        (2, "blank", ""),
        (3, "blank", ""),
        (3, "blank", ""),
        (2, "node", "⸦cli.py convert⸧"),
        (3, "node", "transpile to the other language"),
        (3, "node", "⸦-o⸧ writes a file"),
        (2, "node", "⸦cli.py lint⸧"),
        (3, "node", "report on a document"),
        (3, "node", "⸦--strict⸧ fails on anything"),
        (2, "node", "⸦cli.py check⸧"),
        (3, "node", "round-trip it twice"),
        (3, "node", "and diff what changed"),
    ]),
    ("A whole document", [
        (1, "node", "Release notes"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "The ⸢breaking⸣ change"),
        (3, "metanode", "⸋ $heading"),
        (3, "node", "Config keys moved under ⸦server⸧."),
        (3, "node", "Old keys still work in ⹙0.9⹚, and warn."),
        (2, "node", "Checklist"),
        (3, "metanode", "⸋ $heading"),
        (3, "metanode", "⸋ $checkbox-list"),
        (3, "node", "Update the config"),
        (4, "metanode", "⸋ $checked"),
        (3, "node", "Redeploy"),
    ]),
]

CSS = """
:root {
  --bg: #ffffff; --fg: #1a1a1a; --muted: #6a6a6a; --rule: #e2e2e2;
  --panel: #f7f7f7; --accent: #b34700; --mark: #fff3b0;
}
:root:not([data-theme="light"]) { }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #16181c; --fg: #e6e6e6; --muted: #9aa0a6; --rule: #2c3036;
    --panel: #1d2025; --accent: #ff9d5c; --mark: #4a4322;
  }
}
:root[data-theme="dark"] {
  --bg: #16181c; --fg: #e6e6e6; --muted: #9aa0a6; --rule: #2c3036;
  --panel: #1d2025; --accent: #ff9d5c; --mark: #4a4322;
}
* { box-sizing: border-box; }
body {
  background: var(--bg); color: var(--fg); margin: 0; padding: 2rem 1.5rem;
  font: 15px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif;
}
h1 { font-size: 1.35rem; margin: 0 0 .3rem; }
.lede { color: var(--muted); max-width: 62ch; margin: 0 0 2rem; }
section { margin: 0 0 2.4rem; }
h2 { font-size: .82rem; text-transform: uppercase; letter-spacing: .07em;
     color: var(--muted); margin: 0 0 .6rem; font-weight: 600; }
.cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 1px; background: var(--rule); border: 1px solid var(--rule);
        border-radius: 6px; overflow: hidden; }
@media (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
.pane { background: var(--panel); padding: .85rem 1rem; min-width: 0; }
.pane > .label { font-size: .7rem; text-transform: uppercase; letter-spacing: .06em;
                 color: var(--muted); margin-bottom: .5rem; }
pre { margin: 0; white-space: pre-wrap; word-break: break-word;
      font: 13px/1.7 ui-monospace, "DejaVu Sans Mono", Menlo, monospace; }
/* MarkRight source is never re-wrapped. A soft wrap can fall inside the line
   prefix: word-break splits a rail run mid-way, so a depth-10 node reads as
   depth 8 followed by depth 2, and even without it the EM SPACE is Line_Break
   class BA, so the marker can be carried to the next line away from its rail.
   Measured in this browser, in a narrow pane. It never reaches the bytes — a
   copy of soft-wrapped text comes back byte-identical, and the parser splits
   on real newlines — so this is legibility, not corruption. The pane scrolls
   rather than wrapping. */
/* The MarkRight pane is proportional; the Markdown pane beside it stays
   monospace, because a pipe table needs the column alignment.

   Monospace gives every character the same advance — that is what the word
   means — so EM and EN collapse into one width and the stepped line prefix
   cannot be seen at all. Rendering MarkRight in it makes the one view built to
   show the format hide the part of it that is typographic.

   DejaVu Sans is named first because it carries Box Drawing and Supplemental
   Punctuation in a single proportional face, which is what stops the rail
   being cherry-picked across fonts at mismatched sizes. */
pre.source { white-space: pre; word-break: normal; overflow-x: auto;
             font-family: "DejaVu Sans", "Noto Sans", system-ui, sans-serif; }
.rendered { background: var(--bg); overflow-x: auto; }
.rendered :first-child { margin-top: 0; }
.rendered :last-child { margin-bottom: 0; }
.rendered ul { padding-left: 1.2rem; }
.rendered code { background: var(--panel); padding: .1em .35em; border-radius: 3px;
                 font-size: .9em; }
.rendered table { border-collapse: collapse; font-size: .9em; }
.rendered th, .rendered td { border: 1px solid var(--rule); padding: .25em .5em; }
.rendered blockquote { margin: 0; padding-left: .8em; border-left: 3px solid var(--rule);
                       color: var(--muted); }
.joiner { color: var(--accent); background: var(--mark); border-radius: 2px;
          padding: 0 .1em; font-weight: 700; }
.warn { color: var(--accent); font-size: .8rem; margin-top: .6rem; }
"""


def build(lines):
    head = SOH + "MarkRight" + US + US.join([VERSION, "boxdraw", ""]) + CR
    body = [
        RAIL_CONTENT * depth + EM + MARK_BLANK if kind == "blank"
        else (RAIL_CONTENT if kind == "node" else RAIL_OTHER) * depth
        + EM + MARKER_OF_KIND[kind] + EN + text
        for depth, kind, text in lines
    ]
    return "\n".join([head] + body)


def show_joiners(text: str) -> str:
    return html.escape(text).replace(JOINER, '<span class="joiner">⁠WJ⁠</span>')


def main() -> None:
    from markdown_it import MarkdownIt

    renderer = MarkdownIt("commonmark").enable(["strikethrough", "table"])
    try:
        # Task lists are a GFM extension; without it a checkbox renders as the
        # literal text [x], which would misrepresent correct output as wrong.
        from mdit_py_plugins.tasklists import tasklists_plugin

        renderer.use(tasklists_plugin)
    except ImportError:
        pass
    out = [
        f"<title>MarkRight output preview</title><style>{CSS}</style>",
        "<h1>MarkRight → Markdown, as a person would meet it</h1>",
        '<p class="lede">Middle column is the emitted Markdown. The word joiner '
        "is invisible in a real editor; it is marked here so its placement and "
        "frequency can be judged rather than taken on trust.</p>",
    ]

    for title, lines in EXAMPLES:
        source = build(lines)
        markdown, warnings = mr_to_md(source)
        out.append(f"<section><h2>{html.escape(title)}</h2><div class='cols'>")
        out.append(
            '<div class="pane"><div class="label">MarkRight</div><pre class="source">'
            + html.escape("\n".join(source.split("\n")[1:]))
            + "</pre></div>"
        )
        out.append(
            '<div class="pane"><div class="label">Markdown emitted</div><pre>'
            + show_joiners(markdown)
            + "</pre></div>"
        )
        out.append(
            '<div class="pane rendered"><div class="label">Rendered</div>'
            + renderer.render(markdown)
            + "</div>"
        )
        out.append("</div>")
        if warnings:
            out.append('<p class="warn">' + html.escape("; ".join(warnings)) + "</p>")
        out.append("</section>")

    with open("preview.html", "w", encoding="utf-8") as handle:
        handle.write("\n".join(out))
    print("wrote preview.html")


if __name__ == "__main__":
    main()
