"""Markdown this project did not write.

Swapping the hand-rolled reader for markdown-it-py was done so documents from
anywhere would parse, not only the ones to_markdown emits. These tests hold that
claim to three things:

  no crash          every construct reaches a node or a warning, never an
                    exception
  fixed point       the second trip changes nothing, so importing a document
                    twice cannot drift
  nothing silent    every word survives, or something says why it did not

Byte identity is not among them and never could be: a document written by hand
uses spellings the writer canonicalises, and mixed content under one parent
degrades in ways recorded in the mapping document.
"""

import re

import pytest

from from_markdown import parse_markdown
from from_markdown import transpile as md_to_mr
from to_markdown import transpile as mr_to_md

README = """\
Project Title
=============

A paragraph with a [reference link][ref], and some `inline code` plus **bold**,
*italic*, _underline_ and __highlight__.

Sub heading
-----------

- alpha
- beta
  - nested
- gamma

[ref]: https://example.com/ref
"""

PROSE = """\
# Notes

A first paragraph that runs on
across two source lines.

A second paragraph entirely.

## Deeper

Content beneath the second heading.
"""

TABLE_DOC = """\
# Numbers

| Metric | Value |
|:-------|------:|
| Uptime | 99.9% |
| Errors | 12    |
"""

QUOTED = """\
# Quoting

> A quote with **markup** in it.

After the quote.
"""

TASKS = """\
# Todo

- [ ] one
- [x] two
- [ ] three
"""

CODE = """\
# Code

```python
def greet(name):
    return f"hi {name}"
```

After the fence.
"""

DOCUMENTS = {
    "readme": README,
    "prose": PROSE,
    "table": TABLE_DOC,
    "quoted": QUOTED,
    "tasks": TASKS,
    "code": CODE,
}

WORD = re.compile(r"[A-Za-z0-9.%_]+")


def words(text: str) -> set[str]:
    """Content words, with markup, link targets and reference labels stripped.

    A reference label is Markdown's own bookkeeping, not content — the link
    resolves to its target on import and the label has nothing to survive as.
    """
    stripped = re.sub(r"^\[[^\]]+\]:.*$", "", text, flags=re.M)       # link definitions
    stripped = re.sub(r"\[([^\]]*)\]\[[^\]]*\]", r"\1", stripped)     # [text][label]
    stripped = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", stripped)      # [text](target)
    stripped = re.sub(r"[*_~`>#|:\\-]", " ", stripped)
    return {w for w in WORD.findall(stripped) if w.strip(".")}


@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_imports_without_crashing(name):
    assert md_to_mr(DOCUMENTS[name]).startswith("␁MarkRight")


@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_second_trip_is_a_fixed_point(name):
    once = md_to_mr(DOCUMENTS[name])
    markdown, _ = mr_to_md(once)
    assert md_to_mr(markdown) == once


@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_no_word_is_lost(name):
    source = DOCUMENTS[name]
    markdown, _ = mr_to_md(md_to_mr(source))
    missing = words(source) - words(markdown)
    assert not missing, f"lost {sorted(missing)}"


@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_import_is_quiet_on_supported_constructs(name):
    assert not parse_markdown(DOCUMENTS[name]).warnings


def test_unsupported_blocks_are_reported_not_dropped_silently():
    """A thematic rule is ruled unsupported and raw HTML has no passthrough, so
    both vanish — but a document that quietly loses content is worse than one
    that says what it lost."""
    doc = parse_markdown("# Title\n\n---\n\n<div>raw</div>\n\nText.\n")
    assert any("hr" in w for w in doc.warnings)
    assert any("html_block" in w for w in doc.warnings)


def test_setext_heading_becomes_a_heading():
    assert "⸋ $heading" in md_to_mr("Title\n=====\n")


def test_reference_link_resolves_to_its_target():
    out = md_to_mr("See [it][a].\n\n[a]: https://example.com/x\n")
    assert "⸈¹ https://example.com/x" in out


def test_hard_break_survives_as_a_hard_continuation():
    once = md_to_mr("one\\\ntwo\n")
    assert "└" in once
    markdown, _ = mr_to_md(once)
    assert markdown.rstrip().endswith("\\\ntwo")


def test_soft_wrap_survives_as_a_soft_continuation():
    once = md_to_mr("one\ntwo\n")
    assert "╰" in once


# --- MarkRight's own metacharacters, arriving as content ---------------------
#
# A document *about* MarkRight is full of them, and this project's README is
# one. Written through unescaped they reparse as markup on the way back, which
# is what `cli.py check README.md` found.

METACHARACTERS = [
    ("a bracket pair", "The ⸢bracket pair⸣ is bold in MarkRight."),
    ("one bracket", "The ⸢ glyph opens a bold span."),
    ("every bracket", "Openers ⸢⹙⹛⸤⁽₍⸡⸦⸉⸌ and closers ⸣⹚⹜⸥⁾₎⸠⸧⸊⸍."),
    ("inside a code span", "A chip holding `⸢bold⸣` markup."),
    ("beside real markup", "Mixed **bold** with a literal ⸢ and ⸣ pair."),
    # ␛ is not among these. It is not content that needs escaping — it *is*
    # the escape, and it binds in the Markdown parser as much as in MarkRight's,
    # so a bare one here would take the character after it. See test_escaping.
    # The ref separator cuts a link's display text from its key, so an
    # unescaped one inside the display text cuts it in the wrong place.
    ("the ref separator in a link", "A [link ⸈holding one](https://example.com)."),
    ("a closer in a link", "A [link ⸣holding one](https://example.com)."),
]


@pytest.mark.parametrize(
    "markdown", [m for _, m in METACHARACTERS], ids=[n for n, _ in METACHARACTERS]
)
def test_a_metacharacter_survives_as_content(markdown):
    back, _ = mr_to_md(md_to_mr(markdown))
    assert back == markdown


@pytest.mark.parametrize(
    "markdown", [m for _, m in METACHARACTERS], ids=[n for n, _ in METACHARACTERS]
)
def test_a_metacharacter_is_escaped_on_the_markright_side(markdown):
    """Not merely that it round-trips — that it round-trips because it was
    escaped, rather than by some accident of the text."""
    assert "␛" in md_to_mr(markdown)


def test_escaping_does_not_reach_the_markdown_side():
    """The escape is MarkRight's; Markdown must never see one."""
    back, _ = mr_to_md(md_to_mr("The ⸢bracket pair⸣ here."))
    assert "␛" not in back
