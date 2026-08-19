# MarkRight — indent rail and line marker glyphs

- Status: settled 2026-08-18. Supersedes the parallelogram scheme in *Node structure markers*, and supersedes the ⮞ ⮚ ⭢ ⮡ marker set carried in the previous revision of this document.
- Scope: the depth rail, the four line markers, the separators, and the line-prefix grammar. Nothing else.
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
| ┄ | U+2504 | BOX DRAWINGS LIGHT TRIPLE DASH HORIZONTAL | metanode |
| ╰ | U+2570 | BOX DRAWINGS LIGHT ARC UP AND RIGHT | soft break |
| └ | U+2514 | BOX DRAWINGS LIGHT UP AND RIGHT | hard break |

### Separators

| glyph | codepoint | name | position |
|:---:|---|---|---|
| — | U+2003 | EM SPACE | after the rail run |
| — | U+2002 | EN SPACE | after the marker |

---

## 2. Line grammar

```
<rail>{n}  EM SPACE  <marker>  EN SPACE  <text>
```

- `n` = depth. **Every line carries at least one rail glyph**, including depth 1.
- The rail glyph is uniform within a line, chosen by the line's own type rather than by its ancestry.
- The marker occupies exactly one position.

### Rail-to-marker pairing

| line type | rail | marker |
|---|:---:|:---:|
| content node | ┋ | ━ |
| metanode | ┊ | ┄ |
| soft-break continuation | ┊ | ╰ |
| hard-break continuation | ┊ | └ |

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

| | ┋ | ┊ | ━ | ┄ | ╰ | └ |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| General_Category | So | So | So | So | So | So |
| East_Asian_Width | A | A | A | A | A | A |
| Bidi_Mirrored | no | no | no | no | no | no |
| Script | Common | Common | Common | Common | Common | Common |
| NFKC-stable | yes | yes | yes | yes | yes | yes |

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

---

## 5. Known accepted defects

**└ U+2514 is cherry-picked by Noto Sans Math at 838**, where ╰ U+2570 falls through to CJK at 1000. The two break markers therefore resolve from different faces at different design sizes in any chain ranking Math above CJK. No tofu, but a size mismatch. **Accepted rather than fixed.**

Nine other Box Drawing characters are taken by Noto Sans Math on the same pattern — ─ ┌ ┐ ┘ ═ ╷ at 838, ╱ ╲ at 600, ┆ at 433 — all light variants, no heavy variant among them. Documented for the Noto project in `noto-boxdrawing-issue.md`.

**Nothing is left in reserve.** ┆ and ┇ are the only other quadruple/triple vertical pair, and ┆ is compromised. A third rail role would need ╎ ╏ from the Neutral group, reintroducing the mixed-width-class problem.

---

## 6. Open items

- **Normalisation posture is NFC-only, and needs stating normatively.** Both separators are NFKC-unstable and fold to U+0020, losing the width distinction. The superscript ordinals in the metadata taxonomy are also NFKC-unstable (¹ → 1). Every glyph in §1 is NFKC-stable; only the separators and the ordinals are at risk.
- **Separator line-break class.** U+2003 and U+2002 need their Line_Break class confirmed against the wrap hazard — a break-after class would permit a wrap between the rail run and the marker. U+202F (GL, glue) is the safe form if either turns out breakable.
- **Monospace collapses the separator distinction.** Noto Sans Mono gives EM and EN the same 600, as any monospace font must, so `rail EM marker EN text` renders identically to single spaces in a console. The stepped rhythm exists only in proportional output. Decide which form is canonical.
- **Leading breaks vertical joins.** Vertical Box Drawing glyphs are drawn overshooting the em box to bridge lines — ink height 1151 in Noto Sans Mono, 1080 in DejaVu Sans, 938 in Noto Sans CJK. The rail joins vertically only at line-height at or below that ratio. Terminals are 1.0 by definition; prose is typically 1.5. No font can compensate. Constrains anything that displays MarkRight source.
- **Unicode annex entries** for all six glyphs are outstanding — one `#Unicode` node each with Char, Unicode Name, Codepoint, Block, Roles.
- **Soft wrap has no encoding.** The superseded ▭ ▬ scheme distinguished a real line break from convenience wrapping; the current scheme distinguishes soft break from hard break instead. Needs a decision.

---

## 7. Superseded

- *Node structure markers* — the ▰ ▱ scheme, where the filler run was white and the final glyph carried the type. The current scheme inverts this: the rail carries type, the marker carries line role. The two readings collide silently on the same string, which is why the version header is required.
- *Continuation lines* — the ▭ ▬ rectangle scheme, and with it the black/white distinction between a real line break and convenience wrapping.
- The previous revision of this document, which specified ⮞ ⮚ ⭢ ⮡ (U+2B9E, U+2B9A, U+2B62, U+2BA1) as the marker set. Those measure 745/745/754/754 in Noto Sans Symbols 2 — the tightest four-set found — but are absent from the Android system font stack entirely, confirmed by direct scan.
