# MarkRight

A deterministic, node-focused markup and structure system, and a bi-directional
transpiler between it and GitHub Flavored Markdown.

MarkRight is a tree, not a document flow. Every line is one node, its depth
carried by a rail of Box Drawing glyphs and its role by a single marker:

```
┋ ━ Release notes
┊┊ ┄ ⸋ $heading
┋┋ ━ The ⸢breaking⸣ change
┊┊┊ ┄ ⸋ $heading
┋┋┋ ━ Config keys moved under ⸦server⸧.
```

## Run it

```bash
python3 -m pip install -r requirements.txt
```

```bash
python3 -m pytest -q
```

| | |
|---|---|
| `python3 preview.py` | writes `preview.html` — source, emitted Markdown, rendered, side by side |
| `python3 roundtrip.py` | the worked examples, both directions |
| `python3 lint.py FILE` | lint a MarkRight document |
| `python3 renderers.py 'TEXT'` | render one Markdown string through every implementation installed |
| `python3 separator_probe.py` | regenerate the delimiter-separator probe document |

Hypothesis example counts come from profiles in `conftest.py`:

```bash
HYPOTHESIS_PROFILE=thorough python3 -m pytest -q
```

## The modules

| | |
|---|---|
| `markright.py` | line grammar, rail, markers, inline spans. Depends on nothing. |
| `to_markdown.Options` | transpiler switches; see the mapping document §1 |
| `to_markdown.py` | MarkRight → GFM |
| `from_markdown.py` | GFM → MarkRight, over markdown-it-py |
| `lint.py` | reports on a document, never rejects one |
| `renderers.py` | one Markdown string through every implementation on the machine |

## The documents

| | |
|---|---|
| `markright-glyph-spec.md` | the rail, the four markers, the separators, the line grammar |
| `markright-markdown-mapping.md` | what the transpiler does, what does not survive, and why |
| `separator-probe.md` | paste-into-a-renderer test for delimiter separators |
| `tsr-gate-defects-2026-08-16.md` | defect report against the Tana write gate |

## Two things worth knowing

**Crossing spans are valid data.** `⸢contained to ⹙the EU⸣ tier only⹚` is a bold
span and an italic span that cross. Markdown has no representation for that, so
the writer closes and reopens — and the reader recovers the original by reading
what each *character* wears rather than how the delimiters nest.

**The round trip canonicalises rather than preserving bytes.** What holds is
idempotence: a canonical document is a fixed point, and so is any Markdown
document after one pass. The properties are in `test_properties.py`, and the
limits that were measured rather than assumed are in `test_overlaps.py` and
§6 of the mapping document.
