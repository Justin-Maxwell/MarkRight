# MarkRight ⟷ Markdown

- Status: implemented and tested, 2026-08-19. This records what the transpiler does, not what it might do.
- Scope: the two-way mapping. Not the glyph set — see `markright-glyph-spec.md`.
- Target: **GFM**, decided by MarkRight's own feature set rather than by preference — `$table` and `$checkbox` have no CommonMark form.
- Reading is done by **markdown-it-py**, so any Markdown parses, not only what this project emits.
- Every claim below was measured against four implementations — markdown-it-py, mistune, marko, Python-Markdown — rather than read out of the CommonMark spec. `renderers.py` runs the comparison; `test_renderers.py` enforces it.

---

## 1. Inline

Markdown spells emphasis two ways and strong two ways, and each pair renders identically. That spare spelling is what carries underline and highlight, so all four MarkRight emphases survive rather than collapsing into two.

| MarkRight | Markdown | renders |
|---|---|---|
| bold `⸢ ⸣` | `**` | `<strong>` |
| italic `⹙ ⹚` | `*` | `<em>` |
| underline `⹛ ⹜` | `_` | `<em>` |
| highlight `⸤ ⸥` | `__` | `<strong>` |
| strike `⸡ ⸠` | `~~` | `<del>` |
| chip `⸦ ⸧` | `` ` `` | `<code>` |
| link `⸉ ⸈ ⸊` | `[text](target)` | `<a>` |
| superscript `⁽ ⁾` | `<sup>` | `<sup>` |
| subscript `₍ ₎` | `<sub>` | `<sub>` |
| spoiler `⸌ ⸍` | `<span data-markright="spoiler">` | `<span>` |

**The underscore forms fall back** to the asterisk spelling when the span sits inside a word or crosses another span, because an underscore will not emphasise intraword. That is the only place underline and highlight lose their distinction, and it warns when it happens.

### The dedicated-marks switch

Underline and highlight have two routes, and `Options(dedicated_marks=…)` picks between them.

| | Markdown | inside an HTML block |
|---|---|---|
| **off** (default) | `_` and `__` | `<i data-markright="underline">`, `<b data-markright="highlight">` |
| **on** | `<u>` and `<mark>` | `<u>` and `<mark>` |

Off keeps plain Markdown free of HTML for these, at the cost of the two riding the emphasis spellings. On uses the elements that actually *mean* underline and highlight, at the cost of HTML appearing in ordinary prose.

Where HTML is forced anyway — a table cell, a caption — the off position uses the **presentational** `<i>` and `<b>` rather than `<em>` and `<strong>`. The text is being drawn as italic without meaning emphasis, and those are the tags that say so.

Both positions round-trip exactly. Off survives because of the data attribute: a bare `markright="…"` parses identically in every implementation measured, but is **non-conforming** HTML, while `data-*` is the spec's own mechanism for author data. Without the attribute a plain `<i>` or `<b>` means what it says — italic and bold.

The chip separator `⸵` — `js⸵applyDiscount()` — has no inline form; a code span carries no language.

### The spoiler is carried, not hidden

A spoiler is entirely MarkRight's idea. No Markdown flavour spells one, and HTML has no element that means it. GitHub and Discord's `||bars||` were measured and are literal text in all four implementations, so they are not a carrier.

So it is a span carrying the same `data-markright` attribute that already carries underline and highlight, which is what makes it survive the round trip. The `class="spoiler"` beside it is there so a site's own CSS can actually hide it — nothing in Markdown will.

That is the honest limit: **no renderer conceals a plain span**, so a spoiler reaching Markdown is visible. It is still a large improvement on what happened before, which was to drop it with a warning and lose the author's intent altogether. Raw HTML passes through in three of four implementations and is escaped by mistune's default, exactly as `<sub>`, `<sup>` and `<details>` are (§9).

Reading it back needs one thing the other formats do not. A closing tag carries no attributes, and a bare `<span>` means nothing, so `</span>` cannot say what it closes — the reader keeps a stack of what each opening tag declared and matches closers against it.

### Escaping on the way in

A Markdown document may contain MarkRight's own glyphs as ordinary text, and a document *about* MarkRight is full of them. Every one is escaped with `␛` as it is written, or the text reparses as markup on the way back.

| escaped | why |
|---|---|
| every opener and closer | `The ⸢bracket pair⸣` would come back **bold** |
| `␛` itself | an escape consumes the character after it, so a bare one eats a space |
| the ref separator `⸈` | it cuts a link's display text from its ref key, so an unescaped one cuts in the wrong place |

`⸵` is deliberately not escaped: nothing reads it yet, so escaping it would only make the output uglier. It joins the set the day it means something.

Recovering this needs one more thing from the reader. Resolving an escape puts the bare character back, so `parse_inline` also returns **which positions arrived escaped** — without that, a link whose display text contains `⸈` is indistinguishable from one carrying a ref key.

This was found by `cli.py check README.md`, on this project's own README.

### ␛ belongs to the transpiler, not to MarkRight

It binds in **every parser the transpiler runs**, and there is no exception for code spans or fences. An exception is exactly what makes CommonMark's own backslash hard to reason about, where `` `\` `` is a code span holding a backslash because code spans bind tighter.

So it binds on the Markdown side too, before markdown-it is allowed to look:

```
A `x␛`  here.   ->   A `x`  here.
```

That is not a code span. `␛`+`` ` `` is an escaped backtick, so there is no closing delimiter, and a bare backtick travels on as content. Implementing it means resolving `␛` against the raw source and swapping each escaped character for a placeholder, since markdown-it has to have stopped seeing it as a delimiter before it parses.

**Runs count linearly, not pairwise.** One `␛` comes off per pass and what remains travels on, so the count is how many parsers a character still has to survive as ordinary text — a countdown, not a nesting depth. `␛␛␛␛*` reads as `␛␛␛*`.

Two things follow.

`␛␛⸣` is a doubly-escaped `⸣`, so it is not a closer and `⸢bold␛␛⸣` closes nothing. That is the notation saying what it says: a run directly before a bracket *is* the escape of that bracket, so a span boundary never sits directly after one.

And a round trip **spends one level**, because it is a parser:

```
A ␛␛␛ literal.  ->  A ␛␛ literal.  ->  A ␛ literal.  ->  A  literal.
```

`␛` is therefore the one character that does not survive a round trip unchanged, and the only one for which byte identity is not the goal. Everything the transpiler itself uses `␛` for is stable at once, because the escape is spent on the pass that reads it — `*this␛*` goes to `*this*` and stays there.

**This document is the counter-example.** It is prose *about* the escape, so it is full of bare `␛`, and `cli.py check` on it is not idempotent: every escape in the text above is spent reading it. Documentation about an escape character is the one genre that cannot survive its own transpiler, and no amount of doubling fixes it — doubling only buys another pass.

### Escaping on the way out

MarkRight spells its own formatting with brackets, so `*` `_` `` ` `` `[` are ordinary content — and content Markdown reads as markup. The protection is a **backslash**, which is Markdown's own mechanism and returns the exact character. A lookalike substitution such as `＊` was measured and rejected: it does stop the emphasis in all four renderers, but the reader then gets `＊`, so `__init__` comes back as `＿＿init＿＿` and is no longer the name of the method. It also collides with fullwidth punctuation, which is ordinary in CJK typography.

What gets a backslash is decided by `hazards.py`, and the two mechanisms there are not the same thing:

| | what makes it markup |
|---|---|
| `*` `_` `~` | a **pair** — a run that can open and a later one that can close, by CommonMark's flanking rules |
| `` ` `` | two runs of **equal length**, wherever they sit; flanking plays no part |
| `[ ]` | a pair followed by `(` or `[`. A bare pair is literal text, and MarkRight emits no reference definitions for one to resolve against |
| line starts | position only — `* ` `- ` `#` `>` `1.` a fence, a thematic break |

**A footnote asterisk is safe, and that falls out of the rules rather than being special-cased.** It hugs the end of a word, so it is right-flanking only: it can close, and nothing opens. Two of them still cannot emphasise. `Terms apply*`, `Free* shipping* applies` and `Match *.py and *.md files` all reach Markdown untouched.

Underscore carries the extra intraword restriction, so `snake_case_name` needs nothing either — but `__init__` does, because its runs sit against spaces on the outside and genuinely would come back bold.

Measured against the real round trip over 20,000 random strings drawn from `` *_`[]()~#>-.! a1 ``: **nothing that would break is left unprotected.** About a third of that line noise is protected when it would have survived anyway, which costs one backslash; on prose the rate is far lower, and 18 of 24 sample lines carry none.

Two things it cannot fix. Four leading spaces make an indented code block and no escape prevents that, so it warns. And a backslash is literal inside a code span, so protection stops at its edges — nothing there needs it, because the content is verbatim to Markdown either way.

### The two escapes meet at the passthrough

A character that arrived through `␛` is **exempt** from the Markdown protection and goes out bare. That is the author saying "emit real Markdown syntax", and it is the only way to say it.

```
*this␛*   ->   *this*   ->   ⹙this⹚
```

The escaped asterisk is invisible to the hazard test, so the bare one is a lone run, so neither is protected and both reach Markdown. Markdown reads them as emphasis, and reading that back says emphasis. That is documented behaviour, not a defect — and it is stable, since the second pass changes nothing.

`cli.py lint --markdown-hazards` reports what would be escaped, as MR021. It is off by default because nothing it finds is broken.

## 2. Blocks

A list keyword scopes to the **subtree**, not to the node carrying it. It says how that node's children present, never that the node itself takes a bullet.

**A block that arrives empty is written ┅.** An empty list item, an unlabelled checkbox, an empty heading, a code fence opening on a blank line, an empty summary, an empty cell — every construct the author wrote and left empty takes the blank node marker rather than a bare ━ with nothing after it. On the way in that is decided by construction: nodes standing for a source block are made through the builder's `attach` helper and marked there, while the builder's own scaffolding is constructed directly and is not. On the way out an unmarked empty content node is an **error**, because ┅ is available to say the emptiness was meant and nothing else in the format is.

Markdown holds this only where it has a spelling for an empty block — a bare bullet, an empty cell. It has none for an empty paragraph, so a blank node outside a list or table still does not survive the trip out. That is a limit of the target, not of the marker.

| | |
|---|---|
| `$heading` | ATX heading, level from node depth, clamped at 6 |
| `$unordered-list` | every child takes a bullet, leaves included |
| `$ordered-list` | every child takes a number |
| `$checkbox-list` | every child takes a checkbox |
| `$checkbox` / `$checked` | this node takes a checkbox, unchecked or checked |
| `$blockquote` | this node and its whole subtree are quoted |
| `$blockcode[=lang]` | fenced, content verbatim, further lines as hard breaks |
| `$table[=headerless]` | this node is a table; its first child holds the column titles unless it declares none — see §3 |
| `$center` / `$right` | column alignment, on a column title |

**With no keyword**, a child takes a bullet only when it has children of its own — a list is the only thing in Markdown that carries unbounded depth, since headings cap at six and do not nest. Once a node is a list item its whole subtree stays in the list, because dropping back to a paragraph would lose the level.

| `$collapsible` / `$collapsed` | `<details open>` / `<details>`, node text as the `<summary>` |
| `$centered` | wrapped in `<div align="center">` |
| `$styleclass=name` | wrapped in `<div class="name">` |
| `$definition` | `<dl>`, node text as the `<dt>`, children as the `<dd>` |

The last four, and superscript and subscript above, are emitted as **HTML**. No Markdown flavour spells any of them another way — §8 measures the alternatives. MarkRight's rule against HTML governs MarkRight's own syntax; what the Markdown side carries is Markdown's business, and this is what Markdown does. Nothing HTML ever reaches the MarkRight side, which `test_html_keywords.py` asserts directly.

`$description` remains unimplemented, and the spec records it as tentative and not fully designed.

## 3. Tables

A container node marked `$table`, whose own text is the caption, holding a row of column titles and then one node per data row. No row tag and no cell tag — position carries both.

**The keyword sits on the container**, which is the thing it describes. It named the first column title in an earlier revision, which made a table-level fact the property of one cell and left column alignment competing with it for the same node.

**The column titles are the first child.** A header row and a data row are otherwise the same kind of thing, so nothing distinguishes them but position.

**The leftmost cell is the row, not a child of it.** A row's first column is what identifies it, so it *is* the node and the remaining cells hang beneath. That holds for the column titles too, whose first one is the header row node itself. A table therefore contains **no scaffolding nodes at all** — the earlier shape needed one per row plus one for the header.

**A cell the author left empty is written ┅, not ━ with nothing after it.** GFM's `| | |` is two column titles that are deliberately blank, which is how a borderless two-column layout is spelled; without ┅ they are byte-identical to cells that went missing, and the shape cannot round-trip them. See §1 of the glyph spec.

```
┋ ━ Quarterly results        the container — its text is the caption
┊┊ ┄ ⸋ $table
┋┋ ━ Region                  first column title, and the header row
┋┋┋ ━ Revenue                further column titles
┋┋┋ ━ Change
┋┋ ━ EU                      first cell, and the row
┋┋┋ ━ 1.2M                   further cells
┋┋┋ ━ +8%
┋┋ ━ US
┋┋┋ ━ 3.4M
┋┋┋ ━ +2%
┋┋ ━ APAC
┋┋┋ ━ 0.9M
┋┋┋ ━ −4%
```

An untitled table's container has no caption to carry, so it is written ┅:

```
┋ ┅
┊┊ ┄ ⸋ $table
┋┋ ━ Key
┋┋┋ ━ Value
┋┋┋ ━ Default
┋┋ ━ host
┋┋┋ ━ phenom
┋┋┋ ━ localhost
```

**Markdown has no caption**, so it is carried by the paragraph immediately before the table, with a blank line between. Dropping the blank line to bind them was measured and does not work: markdown-it and mistune let a table interrupt a paragraph, but **marko and Python-Markdown read the whole thing as one paragraph of literal pipes** — no table at all. So the blank line stays, and with it the cost: a genuine paragraph there is read as a caption. No text is lost and the shape is stable across further trips, but it is a convention rather than a fact about GFM.

**Markdown has no headerless table**, so a MarkRight table with no column titles gets an empty header row and a warning, rather than ceasing to be a table. The table declares it — `⸋ $table=headerless` on the container — rather than leaving a node empty and expecting a reader to infer it. That was the last place in the format where emptiness carried structural meaning, and removing it is what lets MR008 apply to every empty content node without exception.

The distinction survives inside MarkRight but not through GFM: `$table=headerless` and a table whose column titles are blank both emit `|  |  |`, so a headerless table read back from its own Markdown returns as blank column titles. An HTML table can omit the header row outright and would carry it, at the cost of the readable pipe form.

A row longer than the header keeps its cells in MarkRight, per error-tolerant parsing, but every GFM renderer discards the surplus — so that is warned about rather than hidden.

**Two things a pipe table cannot do**, both measured rather than assumed:

| | |
|---|---|
| span columns | GFM has no syntax. MultiMarkdown's `\|\|` is *inert* in a GFM table — it produces an empty cell, not a span |
| carry a caption element | the first row **is** the header row, so a caption there would take its place and demote the column titles to data |

The other flavours' caption syntaxes are worse than the preceding paragraph, not better. Pandoc's `: Caption` renders as a literal paragraph `: The caption`; MultiMarkdown's `[Caption]` is read as **an extra data row**.

The only route to either is an **HTML table**, where `<caption>` is the correct element and `colspan` works. Two reasons that has not been taken. MarkRight has no spanning concept to express — cells are positional children, with no span notion in the spec — so there is nothing yet to carry. And GitHub strips `colspan` and `rowspan` outside repository files, so even the HTML route is context-dependent. If MarkRight ever gains spanning, falling back to an HTML table for those tables alone is the shape to reach for.

## 4. Metadata lines

| sigil | form | Markdown |
|---|---|---|
| `⸈` | expansion | resolved into the link or footnote it targets |
| `⸋` | internal attribute | the keyword's own mapping, per §2 |
| `⸖` | external attribute | no carrier — dropped, warned |
| `⸲` | comment | `<!-- … -->`. Never rendered, which is the point |
| `⸆` | **description** | `<p data-markright="description">…</p>`, or a marked comment under the switch |

`⸆` U+2E06 RAISED INTERPOLATION MARKER is the fifth form, added 2026-08-19. Every other internal attribute is a *directive* that changes how a node renders; a description is *content* that gets rendered. Giving it its own leading character restores the taxonomy's own rule — one glyph classifies a line, with no vocabulary lookup. An interpolation is text inserted by someone other than the original author, which is a description's relationship to its node.

Coverage was measured before choosing: 57 of the 111 unused Supplemental Punctuation codepoints are carried by every one of the 186 faces that carry all four existing sigils, so availability was not the constraint. The paraphrase brackets `⸜ ⸝` read best semantically but are `Pi`/`Pf` and **mirrored**, which is disqualifying for a structural marker. `⸆` matches the four in use exactly: `Po`, East Asian Width Neutral, unmirrored, NFKC-stable.

A description **takes no markup** — nothing is parsed and anything tag-shaped is escaped, which is a simplification rather than a cost.

### The descriptions-as-comments switch

`Options(descriptions_as_comments=True)` sends a description to `<!--markright:description …-->` instead of a paragraph, for a reader who wants them carried but never shown. Both positions round-trip. The marker is what keeps a suppressed description distinguishable from an ordinary comment, since in that mode both are HTML comments.

## 5. Continuations

| MarkRight | Markdown |
|---|---|
| `╰` soft break | a plain newline inside a paragraph |
| `└` hard break | a backslash at end of line |

The backslash spelling is used rather than two trailing spaces because editors strip trailing whitespace and because it is visible in source.

## 6. The word joiner

`U+2060 WORD JOINER` is emitted in one situation: where a crossing span was force-closed and reopened across whitespace, marking that the two runs are one span rather than two. It removes a guess the reader would otherwise have to make.

Its position is load-bearing, and every other position was measured to break something:

| placement | what breaks |
|---|---|
| after a closing `__` run | the run counts as intraword and never closes |
| before an opening run | supplies a non-whitespace left neighbour, so the run stops flanking |
| inside a code span | content there is verbatim, so it becomes text |
| **just inside the reopened span** | works — outside the backticks when the span is a code span |

Ordinary prose emits none. The whole-document example in `preview.py` contains not one.

## 7. What does not survive

Measured, not predicted. Each has a test.

| | |
|---|---|
| three mutually crossing formats | the asterisk run resolves differently from how it was written |
| two spans of one kind crossed by a third | the second opens against the reopened joiner and stops flanking |
| a span beginning or ending on whitespace | a delimiter run cannot flank whitespace |
| coincident span edges against a word character | the merged run is ambiguous |
| underline or highlight inside a word | falls back to italic or bold, warned |
| thematic breaks, raw HTML | no MarkRight form, warned on import |
| a parent mixing list items with ordinary blocks | no keyword can say "some of these", so the bullets are lost |
| a node placed after a deeper heading's subtree | it comes back one level deeper, inside that heading |

**The last one is Markdown's heading model, not a defect.** A heading owns everything after it until the next heading of the same level or higher, so there is no way to write "this block belongs to the `h1`, positioned after the `h2` that precedes it". A MarkRight sibling sitting after a deeper subtree therefore returns as a child of that subtree. The content is intact and the trip is stable from there; only the depth moves.

Giving the node its own `$heading` avoids it, because a heading carries its level explicitly rather than inheriting one from position.

## 8. What the round trip guarantees

Not byte identity — the trip canonicalises. Coincident spans settle into one delimiter order, touching same-kind spans merge, and the per-node checkbox form settles into the subtree form where every sibling carries it.

What holds instead, as properties under hypothesis:

- **Idempotence.** A canonical document is a fixed point. This holds for arbitrary Markdown too, not only for what the writer emits.
- **Formatting preservation.** Whatever the source said each character wore, the returned document says the same.
- **Delimiter balance.** The writer never emits an unclosed delimiter, which would format the rest of a line.
- **Nothing silent.** Every word survives, or a warning says why it did not.

## 9. Superscript, subscript, and collapsible sections

There is no Markdown spelling for any of these. HTML is what every flavour that supports them actually uses, so HTML is what the transpiler emits. Measured across markdown-it-py, mistune, marko and Python-Markdown.

**Superscript and subscript.**

| spelling | result |
|---|---|
| `x^2^` | literal in all four. Not GFM, not CommonMark |
| `H~2~O` | **unsafe** — the GFM spec permits a single tilde for strikethrough, and marko implements that while markdown-it and mistune want two. The same bytes are subscript in one reader and struck text in another |
| `x<sup>2</sup>` | works in three of four, escaped by mistune's default |

HTML is the only route, and it is the one taken. The obvious alternative spelling is not merely unsupported but read inconsistently, which is worse.

**Collapsible sections.** No Markdown syntax exists in any flavour — every implementation is either raw HTML or a tool-specific extension.

| spelling | works in | elsewhere |
|---|---|---|
| `<details><summary>` | three of four here; GitHub, GitLab, Docusaurus | escaped where raw HTML is off |
| `??? note "Title"` (MkDocs Material) | its own toolchain only | literal text |
| `:::details Title` (Docusaurus) | its own toolchain only | literal text |
| `> [!note]- Title` (Obsidian) | Obsidian | **degrades to a plain blockquote** |

`<details>` is what the transpiler emits. The Obsidian form remains the interesting alternative: it is the only variant that fails *gracefully*, reading elsewhere as an ordinary quote with a visible `[!note]-` marker rather than as broken markup. Worth knowing if Obsidian ever becomes a target surface.

## 10. Shape

```
MarkRight text  ⟷  MR tree  ⟷  markdown-it tokens  ⟷  GFM text
```

`markright.py` owns the left half — line grammar, rail, markers, inline spans — and depends on nothing. `to_markdown.py` and `from_markdown.py` own the right half. `lint.py` reports on the tree without gating it: any sequence of characters is a valid document.
