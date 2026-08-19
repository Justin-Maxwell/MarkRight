"""Render one Markdown string through every implementation on this machine.

This is the "what do different systems do" test, run locally and repeatably
rather than by pasting into a website and looking. Each implementation is a
different lineage — CommonMark reference, Python-Markdown's older dialect,
mistune, marko — so agreement across them is real evidence and disagreement
names which family breaks.

Anything not installed is reported as absent rather than silently skipped, so a
thin sample never looks like a thorough one.
"""

import html
import re
import shutil
import subprocess


def _markdown_it(text: str) -> str:
    from markdown_it import MarkdownIt

    return MarkdownIt("commonmark").enable(["strikethrough", "table"]).render(text)


def _mistune(text: str) -> str:
    import mistune

    return mistune.create_markdown(plugins=["strikethrough", "table"])(text)


def _marko(text: str) -> str:
    import marko

    return marko.Markdown(extensions=["gfm"]).convert(text)


def _python_markdown(text: str) -> str:
    import markdown

    return markdown.markdown(text, extensions=["tables"])


def _pandoc(text: str) -> str:
    out = subprocess.run(
        ["pandoc", "-f", "gfm", "-t", "html"],
        input=text, capture_output=True, text=True, check=True,
    )
    return out.stdout


RENDERERS = {
    "markdown-it-py": _markdown_it,      # CommonMark reference port
    "mistune": _mistune,
    "marko": _marko,
    "Python-Markdown": _python_markdown,  # older, pre-CommonMark dialect
    "pandoc": _pandoc,
}

# Strikethrough is a GFM extension, not CommonMark. An implementation without it
# renders ~~ literally, which is a difference in what it supports rather than a
# disagreement about what the output means — so comparisons that use strike have
# to be scoped to this set, or they measure the harness instead of the writer.
SUPPORTS_STRIKE = {"markdown-it-py", "mistune", "marko", "pandoc"}

# Tables are a GFM extension too, and each implementation spells enabling
# them differently. An implementation without them renders the pipes as
# literal text, which is a capability gap rather than a disagreement.
SUPPORTS_TABLE = {"markdown-it-py", "mistune", "marko", "Python-Markdown", "pandoc"}

# Python-Markdown predates CommonMark and runs a different emphasis algorithm,
# so it disagrees on constructs the others read identically — observed on
# coincident closing runs, and on **** where it happened to be right while the
# conformant parsers were not. Kept for comparison, excluded from agreement.
CONFORMANT = {"markdown-it-py", "mistune", "marko", "pandoc"}


def available(needs: set[str] = frozenset()) -> dict[str, callable]:
    found = {}
    for name, fn in RENDERERS.items():
        if "strike" in needs and name not in SUPPORTS_STRIKE:
            continue
        if "table" in needs and name not in SUPPORTS_TABLE:
            continue
        if "commonmark" in needs and name not in CONFORMANT:
            continue
        if name == "pandoc" and not shutil.which("pandoc"):
            continue
        try:
            fn("probe")
        except Exception:
            continue
        found[name] = fn
    return found


TAG = re.compile(r"<[^>]+>")


def formatting_map(rendered: str) -> str:
    """Reduce rendered HTML to one letter per visible character.

    b = bold, i = italic, B = both, s = struck, . = plain. Whitespace is kept
    as-is so an invented gap shows up. This is what actually matters: two
    renderings agree when every character wears the same thing, regardless of
    which tags a given implementation chose.
    """
    body = rendered
    for block in ("p", "div", "html", "body", "code", "pre"):
        body = re.sub(rf"</?{block}[^>]*>", "", body)

    out, active = [], []
    pos = 0
    while pos < len(body):
        match = TAG.match(body, pos)
        if match:
            tag = match.group(0)
            name = re.sub(r"[^a-z]", "", tag.lower())
            if tag.startswith("</"):
                if name in active:
                    active.remove(name)
            else:
                active.append(name)
            pos = match.end()
            continue
        char = body[pos]
        if char == "&":
            end = body.find(";", pos)
            if end != -1:
                char = html.unescape(body[pos:end + 1])
                pos = end
        pos += 1
        if char in "\n":
            continue
        strong = bool({"strong", "b"} & set(active))
        emphasis = bool({"em", "i"} & set(active))
        struck = bool({"del", "s", "strike"} & set(active))
        out.append(
            "s" if struck else
            "B" if strong and emphasis else
            "b" if strong else
            "i" if emphasis else
            char if char.isspace() else "."
        )
    return "".join(out)


def compare(text: str, needs: set[str] = frozenset()) -> dict[str, tuple[str, str]]:
    """name -> (formatting map, visible text)"""
    needs = set(needs) | ({"strike"} if "~~" in text else set())
    needs |= {"table"} if "\n|" in text or text.startswith("|") else set()
    results = {}
    for name, fn in available(needs).items():
        try:
            rendered = fn(text)
        except Exception as error:
            results[name] = ("ERROR", str(error)[:60])
            continue
        stripped = TAG.sub("", rendered)
        visible = html.unescape(stripped).strip()
        results[name] = (formatting_map(rendered), visible)
    return results


if __name__ == "__main__":
    import sys

    print("available:", ", ".join(available()) or "none")
    if len(sys.argv) > 1:
        for name, (shape, visible) in compare(sys.argv[1]).items():
            print(f"{name:<18} {shape:<14} {visible!r}")
