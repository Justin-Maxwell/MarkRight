# MarkRight — indent rail and line marker glyphs

- Status: settled 2026-08-18; revised 2026-08-20 to add ┅, the blank node marker, as version 0.2. Supersedes the parallelogram scheme in *Node structure markers*, and supersedes the ⮞ ⮚ ⭢ ⮡ marker set carried in the previous revision of this document.
- Scope: the depth rail, the five line markers, the separators, and the line-prefix grammar. Nothing else.
- Measurements taken with `fontTools` (`cmap`, `hmtx`, `glyf` bounds) normalised to 1000 units per em; UCD properties from Python `unicodedata` and `uniseg`, UCD 15.0.0.
- Rejected candidates and the measurement that killed each are recorded separately in `marker-set-attempts.md`.

---

## 1. The glyphs

**Every glyph is Box Drawing.** The whole line resolves from a single face — on Android that is `NotoSansCJK-Regular.ttc`, confirmed by direct scan of `/system/fonts`.

### Depth rail

| glyph | codepoint | name | role |
|:---:|---|---|---|
| ┋ | U+250B | BOX DRAWINGS HEAVY QUADRUPLE DASH VERTICAL | content |
| ┊ | U+250A | BOX DRAWINGS LIGHT QUADRUPLE DASH VERTICAL | everything else |

One distinction: **heavy means content, light means anything else.** Metanode and continuation rails are identical; the line's type is carried by the marker.

### Line markers

| glyph | codepoint | name | role |
|:---:|---|---|---|
| ━ | U+2501 | BOX DRAWINGS HEAVY HORIZONTAL | node |
| ┅ | U+2505 | BOX DRAWINGS HEAVY TRIPLE DASH HORIZONTAL | node, empty on purpose |
| ┄ | U+2504 | BOX DRAWINGS LIGHT TRIPLE DASH HORIZONTAL | metanode |
| ╰ | U+2570 | BOX DRAWINGS LIGHT ARC UP AND RIGHT | soft break |
| └ | U+2514 | BOX DRAWINGS LIGHT UP AND RIGHT | hard break |

**┅ is a second spelling of the node marker, not a fifth line type.** A blank
node is a node; readers give it the same kind as ━ and record the emptiness as
a property of the text. What ┅ buys is that emptiness stops being invisible: an
empty cell an author meant and an empty cell something dropped are the same
string under ━ alone, and no reader can tell them apart afterwards.

**A content node that is empty must be written ┅.** Since the spelling exists,
a bare ━ with nothing after it carries no information a reader can act on, and
is a defect rather than a question — linters report it as an error. Nothing
else in the format is held to this, because nothing else has the spelling: ┈ is
held in reserve rather than spent on a blank metanode, and neither break marker
has a variant, so an empty one of those stays a warning.

### Separators

| glyph | codepoint | name | position |
|:---:|---|---|---|
| — | U+2003 | EM SPACE | after the rail run |
| — | U+2002 | EN SPACE | after the marker |

**Exactly one inline whitespace character in each position, and it is mandatory.** A marker jammed against its rail is malformed, not terse — the line still parses, since there is no such thing as a malformed line, but its absence is reported as an error.

Never a *run*. Consuming one would swallow leading whitespace in the node's own text, which is significant: a line of a fenced code block carries its indentation.

**Read lenient, write canonical.** EM and EN are what a writer emits; a reader accepts the whole `Zs` category — every character in it has a fixed advance, which is what a rail needs to stay a rail. That leniency is not theoretical: a monospace font gives EM and EN the same width, so source authored in a console arrives with plain U+0020 and has to parse (§6).

**Tab is accepted on the way in and never on the way out.** It is a positioning control rather than a width, so it cannot hold a rail — but reading it and normalising it away loses nothing, where dropping the line it turns up on would lose content over a keystroke.

Anything that parses but is not EM or EN is reported as `MR006`, severity info.

---

## 2. Line grammar

```
<rail>{n}  EM SPACE  <marker>  EN SPACE  <text>
<rail>{n}  EM SPACE  ┅
```

- `n` = depth. **Every line carries at least one rail glyph**, including depth 1.
- The rail glyph is uniform within a line, chosen by the line's own type rather than by its ancestry.
- The marker occupies exactly one position.
- **A ┅ line stops at the marker.** There is no text for the EN SPACE to separate, and a trailing one would be invisible whitespace on a line whose whole content is its emptiness.

### Rail-to-marker pairing

| line type | rail | marker |
|---|:---:|:---:|
| content node | ┋ | ━ |
| content node, empty on purpose | ┋ | ┅ |
| metanode | ┊ | ┄ |
| soft-break continuation | ┊ | ╰ |
| hard-break continuation | ┊ | └ |

┅ is heavy, so it takes the heavy rail like any other content line. There is no
light counterpart: a metanode with nothing to say is not a shape worth writing,
and ┈ U+2508 is held in reserve rather than spent on one.

### A ┅ that carries text

A contradiction, and one where the two halves are not equally recoverable — the
text cannot be guessed back, the claim of blankness can. So the text wins, the
blankness is dropped, and the line is reported rather than rejected. This
follows the error-tolerant rule: there is no such thing as a malformed line.

### Worked example

```
┋ ━ first node
┊ ╰ line break
┊ └ paragraph break
┊┊ ┄ first node metanode 1
┋┋ ━ first node real child
┊┊ ╰ line break
┊┊┊ ┄ a metanode
┋┋ ━ next sibling subnode
┋┋ ┅
┊┊ └ paragraph break
┋┋┋┋ ━ a later node
┊┊┊┊ ╰ line break
┋┋┋┋┋ ━ a subnode
┊┊┊┊┊┊ ┄ a metanode
┋┋┋┋ ━ a later sibling node
┊┊ ┄ first node metanode 2
```

Depth = rail glyph count. A metanode sits one level deeper than the node it annotates — a metanode is a node, so it occupies a depth position like any other. Zero-indent metadata cannot exist in a nodal tree.

### Version header

```
␁MarkRight␟0.1␟(dialect)␟(user-area)␍
```

Required for any document using this scheme. It exists to discriminate dialects: the parallelogram scheme and this one assign opposite meanings to the same strings, and nothing else distinguishes them.

---

## 3. Properties

| | ┋ | ┊ | ━ | ┅ | ┄ | ╰ | └ |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| General_Category | So | So | So | So | So | So | So |
| East_Asian_Width | A | A | A | A | A | A | A |
| Bidi_Mirrored | no | no | no | no | no | no | no |
| Script | Common | Common | Common | Common | Common | Common | Common |
| NFKC-stable | yes | yes | yes | yes | yes | yes | yes |

Uniform throughout, so the prefix varies together or not at all.

**Separators**: U+2003 and U+2002 are `Zs`, EAW Neutral, and NFKC-**unstable** — both fold to U+0020. See §6.

---

## 4. Measured behaviour

### Rail

The pair passes both tests that eliminated earlier candidates.

**Split test — zero faces carry one without the other**, across 27 regular-weight faces. This is the test that ┆ ┇ failed: Noto Sans Math carries ┆ at 433 and omits ┇ entirely, so in any chain ranking Math above CJK a metanode rail rendered at 43% the width of a content rail at the same depth.

**Advance test — zero mismatches.** Ink height identical within every face:

```
                      ┊              ┋
Noto Sans CJK  (×15)  1000/938       1000/938
DejaVu Sans            602/1080       602/1080
DejaVu Sans Mono       602/1080       602/1080
DejaVu Serif           602/1080       602/1080
FreeMono               600/1000       600/1000
FreeSans              1000/1000      1000/1000
FreeSerif             1000/1000      1000/1000
WenQuanYi Zen Hei     1000/968       1000/968
Noto Sans Mono         600/1151       600/1151
```

### Markers

Advance and ink height, per 1000 upem:

```
                        ╰         └         ━         ┄
Noto Sans CJK     1000/520  1000/520  1000/120   1000/40
Noto Sans Mono     600/648   600/648   600/142    600/71
DejaVu Sans        602/636   602/636   602/168    602/84
FreeSans          1000/540  1000/540  1000/160   1000/80
WenQuanYi         1000/521  1000/521   1000/80   1000/33
```

- Advance is identical to the rail in every face — Box Drawing's tiling contract.
- ╰ and └ are metrically identical in every face; they differ only in corner radius, which is a per-vendor drawing decision.
- ━ and ┄ track each other at a stable ratio, ━ consistently 2 to 2.4× the ink height of ┄.
- Both marker pairs sit much lower in ink than the rail — 120 and 40 against 938 in CJK — so the marker column carries far less ink than the rail column.

### The blank marker

Measured 2026-08-20 against the 325 faces installed on the development machine. FreeSans, FreeSerif and WenQuanYi are not among them and were not re-measured, so they are absent here rather than failing.

```
                        ━         ┅
Noto Sans CJK     1000/120  1000/120
Noto Serif CJK    1000/120  1000/120
Noto Sans Mono     600/142   600/142
DejaVu Sans        602/167   602/167
Adwaita Mono       600/132   600/132
```

**Advance test — zero mismatches**, across the 49 faces carrying either glyph.

**Split test — one face splits**, OpenSymbol, which carries ━ and none of the dashed horizontals. See §5.

┅ is drawn from the same stem as ━ in every face measured: identical advance and identical ink height, differing only in where the stem is interrupted. That is exactly what the marker column needs — a blank line sits on the same rhythm as a line with text, at the same weight, and reads as the same column.

---

## 5. Known accepted defects

**└ U+2514 is cherry-picked by Noto Sans Math at 838**, where ╰ U+2570 falls through to CJK at 1000. The two break markers therefore resolve from different faces at different design sizes in any chain ranking Math above CJK. No tofu, but a size mismatch. **Accepted rather than fixed.**

Nine other Box Drawing characters are taken by Noto Sans Math on the same pattern — ─ ┌ ┐ ┘ ═ ╷ at 838, ╱ ╲ at 600, ┆ at 433 — all light variants, no heavy variant among them. Documented for the Noto project in `noto-boxdrawing-issue.md`.

**OpenSymbol carries ━ but none of ┅ ┉ ┈**, so a chain ranking it above CJK draws the blank marker from a different face than the node marker. Its ━ is already an outlier at advance 332 where every other measured face falls between 600 and 1000, so such a chain is misdrawing the node marker before ┅ is reached. **Accepted rather than fixed**, on the same pattern as the ╰ / └ split above.

**The separators permit a wrap inside the line prefix.** Measured against `LineBreak-17.0.0.txt`: U+2003 EM SPACE and U+2002 EN SPACE are both class **BA**, break-after, so a typographic renderer may carry the marker to the next line away from its rail run. Reproduced in a browser at a 70px column.

**Accepted rather than fixed**, on three findings:

- **It never reaches the bytes.** A copy of soft-wrapped text comes back byte-identical — verified by selection readback, not assumed — and the reader splits on real newlines. This is legibility, not corruption, and no stored document is affected.
- **U+202F would fix only half of it.** It measures **GL**, glue, and does hold the prefix together under the same wrapping CSS down to 40px. But a character-cell terminal cuts at column N and never consults Line_Break class: the same line splits identically with either separator, and a deep enough rail run splits mid-run. Most editors' soft wrap behaves the same way. The swap buys typographic renderers only, and costs the stepped EM/EN rhythm everywhere.
- **The fix belongs to whatever displays the source.** `preview.py` sets `white-space: pre` on the MarkRight pane, which holds the prefix together at any width; the pane scrolls instead of wrapping.

Two related measurements, recorded so they are not re-derived. The rail is **1 cell** under glibc `wcwidth` in every locale tested — en_US, ja_JP, zh_CN, ko_KR — against a CJK control at 2, so `EastAsianWidth=Ambiguous` does not widen by locale; treating Ambiguous as double-width is a per-emulator option, not a locale property. And the rail run does **not** break between its own glyphs under UAX #14: with `word-break: normal` it stays whole, including under `lang="ja"`, so the AI→ID resolution does not produce the break opportunity one might expect.

**Nothing is left in reserve for the rail.** ┆ and ┇ are the only other quadruple/triple vertical pair, and ┆ is compromised. A third rail role would need ╎ ╏ from the Neutral group, reintroducing the mixed-width-class problem.

**The marker column is not as tight.** After ┅, two Ambiguous-width horizontals remain and pass both tests against ━: ┉ U+2509 heavy quadruple dash, and ┈ U+2508 light quadruple dash. That is one spare on each rail weight. ─ U+2500 is not among them — seven measured faces carry ─ without ━, and Noto Sans Math cherry-picks it at 838, the same pattern that killed ┆.

---

## 6. Open items

- **Normalisation posture is NFC-only, and needs stating normatively.** Both separators are NFKC-unstable and fold to U+0020, losing the width distinction. The superscript ordinals in the metadata taxonomy are also NFKC-unstable (¹ → 1). Every glyph in §1 is NFKC-stable; only the separators and the ordinals are at risk.
- **Monospace collapses the separator distinction.** Noto Sans Mono gives EM and EN the same 600, as any monospace font must, so `rail EM marker EN text` renders identically to single spaces in a console. The stepped rhythm exists only in proportional output. Decide which form is canonical.
- **Leading breaks vertical joins.** Vertical Box Drawing glyphs are drawn overshooting the em box to bridge lines — ink height 1151 in Noto Sans Mono, 1080 in DejaVu Sans, 938 in Noto Sans CJK. The rail joins vertically only at line-height at or below that ratio. Terminals are 1.0 by definition; prose is typically 1.5. No font can compensate. Constrains anything that displays MarkRight source.
- **Unicode annex entries** for all seven glyphs are outstanding — one `#Unicode` node each with Char, Unicode Name, Codepoint, Block, Roles.
- **Soft wrap has no encoding.** The superseded ▭ ▬ scheme distinguished a real line break from convenience wrapping; the current scheme distinguishes soft break from hard break instead. Needs a decision.

---

## 7. Superseded

- *Node structure markers* — the ▰ ▱ scheme, where the filler run was white and the final glyph carried the type. The current scheme inverts this: the rail carries type, the marker carries line role. The two readings collide silently on the same string, which is why the version header is required.
- *Continuation lines* — the ▭ ▬ rectangle scheme, and with it the black/white distinction between a real line break and convenience wrapping.
- The previous revision of this document, which specified ⮞ ⮚ ⭢ ⮡ (U+2B9E, U+2B9A, U+2B62, U+2BA1) as the marker set. Those measure 745/745/754/754 in Noto Sans Symbols 2 — the tightest four-set found — but are absent from the Android system font stack entirely, confirmed by direct scan.
