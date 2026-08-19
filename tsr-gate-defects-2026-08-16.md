# TSR write gate — defect report

- Session: 2026-08-16, building the UCD property reference under Glyph-Hunter → Unicode (`FYqrkmcbWwPc`).
- Gate model: `tsr/claude-haiku-4-5`, via `import_tana_paste_enhanced` and `set_node`.
- Scope: roughly 25 gated writes, ~1,100 nodes created, 5 REJECTED, ~40 ADVISE issues raised.
- Every code block below is verbatim from the session — request payloads as sent, gate output as returned.
- Sections 1–4 are defects. Section 5 is true positives, included for calibration. Section 6 is commentary.

---

## 1. Headword demanded on enumeration members

### The defect

The gate demanded relational headwords (`Also`, `Then`, `Instead`) on sibling nodes that were coordinate members of an enumeration, not follow-on assertions in an argument.

This matters more than it first appears, because **a node's name is what every inbound reference renders**. Complying at container level put the headword inside the node name, and the reference subtree now displays link text like `Values at [[Also, Identifier_Type]]`.

### Example 1a — partition headings inside General_Category

Request (excerpt — the seven major classes of `General_Category`, each with value children):

```
- General_Category
  - Source, UnicodeData.txt field 2
  - Two-letter code, first letter names the major class
  - Letters
    - Lu, uppercase letter
    - Ll, lowercase letter
    ...
  - Marks
    - Mn, non-spacing mark
    ...
  - Numbers
    - Nd, decimal digit
    ...
```

Attestations sent with the call:

```
structure:   "Grouped the thirty values under their seven major classes rather than
              listing flat, because the code's first letter already encodes that grouping
              and a flat list of thirty is unnavigable."
terseness:   "Value node carries code and long name only, which is one fact, the value's
              identity. Membership and renderer behaviour split into separate children
              where present."
```

Gate output — six issues, one per partition heading:

```
ADVISE  L14  "Marks"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  The 'Marks' heading does not open with a relational headword; it follows 'Letters' as a coordinate sibling without signaling the relation.
  fix      Change L14 to 'Also: Marks' or 'Then: Marks' to signal the coordinate relationship to the preceding major class.

ADVISE  L21  "Numbers"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  The 'Numbers' heading does not open with a relational headword; it follows 'Marks' as a coordinate sibling without signaling the relation.
  fix      Change L21 to 'Also: Numbers' or 'Then: Numbers' to signal the coordinate relationship to the preceding major class.

ADVISE  L28  "Punctuation"   [same rule, same shape]
ADVISE  L39  "Symbols"       [same rule, same shape]
ADVISE  L47  "Separators"    [same rule, same shape]
ADVISE  L54  "Other"         [same rule, same shape]
```

The problem text names the defect against itself: *"it follows 'Letters' as a coordinate sibling"*. Coordinate siblings in an enumeration are the case that does **not** want a headword.

### Example 1b — property containers

Request (excerpt):

```
- Line_Break
  - Source, LineBreak.txt
  ...
- Grapheme_Cluster_Break
  - Source, GraphemeBreakProperty.txt
  ...
- Word_Break
  ...
- Sentence_Break
  ...
```

Gate output:

```
ADVISE  L83  "Grapheme_Cluster_Break"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  Grapheme_Cluster_Break opens as a sibling to Line_Break without a headword signalling the relation between them.
  fix      Instead, Grapheme_Cluster_Break

ADVISE  L108  "Word_Break"
  problem  Word_Break opens as a sibling to Grapheme_Cluster_Break without a headword signalling the relation between them.
  fix      Also, Word_Break

ADVISE  L133  "Sentence_Break"
  problem  Sentence_Break opens as a sibling to Word_Break without a headword signalling the relation between them.
  fix      Also, Sentence_Break
```

Note the internal inconsistency: three structurally identical positions get `Instead,` for the first and `Also,` for the next two, with no stated reason for the difference.

### Consequence, as read back from storage

```
- Values at [[Also, Joining_Type^ftNWDvpvRrpo]]␃ ^Q0_jMX8G1vi5
- Values at [[Also, Vertical_Orientation^MlMR1vjfsaDS]]␃ ^GC9xCL8BXqpb
- Values at [[Also, Hangul_Syllable_Type^IoNkFara4RQ-]]␃ ^E2yhclMn-qGN
- Values at [[Also, the normalisation quick-check properties^O8-dcWQ5fOyM]]␃ ^JVJIMpzbpsR_
- Values at [[Also, Identifier_Status^kkqBMA_YRWDz]]␃ ^-Zy1Hl3hBt2g
- Values at [[Also, Identifier_Type^6mHqwppM2Wb3]]␃ ^9dncVS1csL5Z
- Values at [[Also, math class under UTR 25^b9wQw13Vb8oU]]␃ ^5WkDknNrOlqd
```

Nine section headings in the property reference carry the same prefix.

### What the fix field should have offered

The gate offered two options at L14 (`'Also: Marks' or 'Then: Marks'`), but both were headwords — it never raised the possibility that the register was wrong for the rule. An alternate-bearing fix would look like:

```
  fix      If these siblings are a sequence of assertions, prefix a relational headword:
             'Also, Marks'
           If they are coordinate members of an enumeration, no headword applies —
           leave the name bare and disregard this issue.
```

---

## 2. Descriptions assessed under node rules

### The defect

A Tana node description is a prose field. It has no children and cannot be split. The gate assessed descriptions with `set_node` under the node-splitting rule and blocked every multi-clause description outright.

### Example 2a — outright block

Request:

```json
{
  "nodeId": "XPI-3UheHrmN",
  "parentId": "FYqrkmcbWwPc",
  "description": "Every property in the Unicode Character Database, grouped as the UCD itself groups them. Each entry names what the property is, which file supplies it, whether glyph-hunter already reads it, and what it is worth for choosing MarkRight structural markers. Coded properties link to their value lists.",
  "context": "Adding a node description to the property reference container, per Justin's instruction that non-detail nodes carry descriptions. The description states what the subtree is for and how to read it, which the child nodes only imply."
}
```

Gate output:

```
REJECTED — TSR gate, 1 issue. Revise and resubmit.

BLOCK  L1  "Every property in the Unicode Character Database, grouped as the UCD itself groups them. Each entry names what the property is, which file supplies it, whether glyph-hunter already reads it, and what it is worth for choosing MarkRight structural markers. Coded properties link to their value lists."
  rule   "A period, comma, colon, or dash joining two facts or phrases is the signal to split nodes."
  problem  Line 1 joins multiple facts with commas and a period: what the property is, which file supplies it, whether glyph-hunter reads it, and what it is worth for MarkRight. These are four separate concerns that should be split into child nodes.
  fix      Split L1 into a terse parent node naming the reference, then create child nodes for: (1) what each property is; (2) which file supplies it; (3) whether glyph-hunter already reads it; (4) what it is worth for choosing MarkRight structural markers. Coded properties link to their value lists as a separate child.
```

The fix is not executable. `set_node`'s `description` argument takes a string; there is no child structure to create inside it.

### Example 2b — the resulting collapse to single clauses

Having no way to satisfy the rule, every subsequent description was written as one clause. The gate then objected to those on different grounds, in three mutually incompatible directions:

```
ADVISE  L1  "Properties that identify and place a character rather than describe its behaviour"
  rule   "One fact or concept per node."
  problem  The node joins two facts with 'rather than': properties that identify-and-place versus properties that describe-behaviour. These are two distinct concepts.
  fix      Split into two nodes: a heading 'Properties that identify and place a character' with a sibling 'Rather, not those that describe behaviour' or restructure as a parent with two children capturing the distinction.
```

```
ADVISE  L1  "Properties taking one value from a fixed coded set"
  rule   "Use a Fragment register: The fewest words to reliably convey the meaning; Parent and child nodes provide the context"
  problem  The heading uses a full noun phrase with article ('Properties taking one value from a fixed coded set') when the parent context already establishes these are properties being catalogued.
  fix      Enumerated properties
```

That last fix proposes the node's own name as its description — circular, and it produces `Enumerated properties — Enumerated properties`.

```
ADVISE  L1  "Six cell-count classes, one of them context-dependent"
  rule   "One fact or concept per node."
  problem  The node joins two facts with a comma: the count of classes and the context-dependency of one class.
  fix      Split into two nodes: 'Six cell-count classes' as parent, with child 'One is context-dependent'
```

### Two angles on this, both needed

**Gate angle — the rule is misapplied.** Descriptions need their own rule. A description is prose whose purpose is to hold the context a bare name cannot. Splitting it is impossible and the instruction to do so is unactionable. Suggested posture: permit a description to carry a single joining mark — one comma, or one em-dash — before the fact-chain rule engages. Two clauses joined once is not a fact chain; three is.

**Author angle — the descriptions were genuinely poor.** The gate was wrong about *why*, but it was right that something was off. The written descriptions restate the node name instead of continuing from it:

| Rendered as | Problem |
|---|---|
| `Catalog properties — Properties that identify and place a character` | "properties" twice in seven words |
| `Enumerated properties — Properties taking one value from a fixed coded set` | same |
| `Line_Break — Forty-seven wrapping classes grouped as UAX 14 partitions them` | acceptable, but the count is not the useful fact |

The description should read as a continuation of the name, with the name elided:

| Better |
|---|
| `Catalog properties — identify and place a character, rather than describe behaviour` |
| `Enumerated properties — each takes one value from a fixed coded set` |
| `Line_Break — wrapping classes, grouped as UAX 14 partitions them` |

That form is both terser and carries more, and it happens to fit a one-joining-mark allowance. So the rule change and the authoring correction converge rather than conflict.

---

## 3. Advice that would corrupt exact identifiers

### The defect

Node names that are literal UCD property identifiers were flagged for containing underscores, with fixes that would make the reference factually wrong.

### Example 3a

Request:

```json
{
  "nodeId": "MlMR1vjfsaDS",
  "parentId": "FNKrE7rvdodJ",
  "name": "Vertical_Orientation",
  "context": "Refactor pass one, stripping the leaked Also headword from a value-list container name so inbound references display cleanly."
}
```

Gate output:

```
set_node OK, verified (exact): name.

ADVISE  L1  "Vertical_Orientation"
  rule   "One fact or concept per node."
  problem  Node name contains an underscore joining two words that should be one concept; 'Vertical_Orientation' reads as a code identifier rather than a fragment register name.
  fix      Vertical orientation
```

### Example 3b

```
ADVISE  L1  "Hangul_Syllable_Type"
  rule   "A name that suffices needs no expansion."
  problem  The node name uses an underscore-separated identifier format (Hangul_Syllable_Type) rather than a more natural fragment register phrasing.
  fix      Consider whether a more concise or naturally-phrased name like 'Hangul Syllable Type' or 'Hangul syllable type' would better serve the fragment register while remaining unambiguous in context.
```

### Why this is wrong

`Vertical_Orientation` is the exact string in `VerticalOrientation.txt` and in every UAX #50 reference. `Hangul_Syllable_Type` likewise. Renaming them breaks the reference's only reason to exist: being greppable against the actual UCD.

The gate's *observation* is correct — it does read as a code identifier, because it is one. The inference from that observation is what fails.

### What the fix field should have offered

The bridge supports inline code spans, and `import_tana_paste_enhanced` re-applies them as real HTML after paste. So the correct suggestion was available:

```
  fix      If this is prose, use natural phrasing:
             Vertical orientation
           If this is a literal identifier, mark it as code so the underscore is
           carried deliberately rather than read as a fact join:
             `Vertical_Orientation`
```

---

## 4. Oscillating advice on the `Also` headword

### The defect

Across eight consecutive gated writes in roughly fifteen minutes, the gate issued four mutually incompatible rulings on the same construct. Each compliance triggered the next objection.

Presented as the actual sequence, because the loop is the finding.

### Step 1 — headword demanded

```
ADVISE  L108  "Word_Break"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  fix      Also, Word_Break
```

### Step 2 — a specific relation verb demanded instead of a generic headword

Request:

```
- Related to [[Bidi_Mirroring_Glyph^NE4jSKKrspBh]], which gives the swap target
- Also related to [[Bidi_Class^TLV63kenX3Ax]], because both feed UAX 9
```

```
ADVISE  L1  "Related to [[Bidi_Mirroring_Glyph^NE4jSKKrspBh]], which gives the swap target"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  L1 opens with 'Related to' but the headword 'Related' is generic and does not name the specific relation between these properties.
  fix      Replace 'Related to' with a more specific headword that names the relation, such as 'Paired with' or 'Complements' to clarify the directional or functional relationship to Bidi_Mirroring_Glyph.
```

### Step 3 — the specific relation verb rejected for lacking `Also`

Complying with step 2, the next write used `Paired with`:

```
- Paired with [[Bidi_Mirrored^jIecMIAYd0jd]], which is the flag this resolves
```

```
ADVISE  L1  "Paired with [[Bidi_Mirrored^jIecMIAYd0jd]], which is the flag this resolves"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  The node opens with 'Paired with' rather than a follow-on headword that names the relation to its siblings (What, Source, Not carried, Assessment).
  fix      Rewrite as 'Also, paired with [[Bidi_Mirrored^jIecMIAYd0jd]], which is the flag this resolves' or 'Reciprocal, [[Bidi_Mirrored^jIecMIAYd0jd]], which is the flag this resolves' to signal the relation to preceding siblings.
```

The step-2 fix and the step-3 fix are direct opposites: step 2 says drop the generic headword for the relation verb, step 3 says restore the generic headword in front of the relation verb.

### Step 4 — `Also` accepted, then rejected for repetition across siblings

Complying with step 3:

```
- Also, contrasted with [[White_Space^Ve03SaT2Bu34]], which is broader
- Also, contrasted with [[Pattern_Syntax^hmZOUaBXEPRQ]], its companion in UAX 31
```

```
ADVISE  L2  "Also, contrasted with [[Pattern_Syntax^hmZOUaBXEPRQ]], its companion in UAX 31"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  L2 repeats the headword 'Also' from L1, but both nodes are siblings describing different relations (one to White_Space, one to Pattern_Syntax); the second should use a different headword to signal its distinct relation.
  fix      Change L2 to: 'Instead, contrasted with [[Pattern_Syntax^hmZOUaBXEPRQ]], its companion in UAX 31' or another headword like 'Also,' if the relations are truly parallel, but then reconsider whether they should be split at all given they both express contrast.
```

The suggested `Instead,` is semantically wrong here — both nodes state contrasts, neither corrects the other. And the fix ends by proposing the original text as an alternative to itself.

### Step 5 — `Also` rejected as the wrong relation type

```
ADVISE  L1  "Also, narrower than [[Extended_Pictographic^Beaj4hnoYjed]], which catches more candidates"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  L1 opens with 'Also' but the relation it names is not a follow-on; it is a constraint or boundary, not a temporal or logical sequence.
  fix      Replace 'Also' with a headword that names the actual relation, such as 'Bounded by' or 'Narrower than' to clarify that this node specifies a tighter constraint than Extended_Pictographic.
```

This fix returns exactly to the construction rejected at step 3 — a bare relation verb with no `Also`.

### Step 6 — `Also` asked to be deleted outright

```
ADVISE  L2  "Also, refines [[Math and Other_Math^-wpOJOjHrEyO]] with per-character behaviour"
  rule   "Follow-on sibling nodes should open with a headword naming the relation. Instead, Then, Because, Also, etc."
  problem  L2 opens with 'Also' but is not a follow-on sibling to L1; both are coordinate relations to the parent, so the second should not repeat the headword.
  fix      Remove 'Also,' from L2, leaving: "refines [[Math and Other_Math^-wpOJOjHrEyO]] with per-character behaviour"
```

Note the reasoning here — *"both are coordinate relations to the parent"* — is the correct analysis, and it is the same analysis the gate declined to apply in section 1, where coordinate siblings were told to add a headword.

### The loop, condensed

| Step | Construct submitted | Ruling |
|---|---|---|
| 1 | `Word_Break` | add `Also,` |
| 2 | `Related to X` | drop generic headword, use specific relation verb |
| 3 | `Paired with X` | add `Also,` in front of the relation verb |
| 4 | `Also, contrasted with X` ×2 | don't repeat `Also` across siblings, use `Instead,` |
| 5 | `Also, narrower than X` | drop `Also`, lead with the relation verb |
| 6 | `Also, refines X` | delete `Also`, coordinate siblings don't take one |

Steps 3 and 5 are exact opposites. Steps 1 and 6 are exact opposites, on identical reasoning grounds.

### Likely underlying cause

The reasoning at each step is individually defensible. What is missing is a stable rule about **which relations take a headword and which do not**, and about **whether a relation verb counts as a headword**. Steps 2 and 3 hinge entirely on that second question and answer it differently.

Two candidate resolutions, either of which would end the oscillation:

- A relation verb (`Paired with`, `Contrasted with`, `Refines`, `Narrower than`) **is** a relational headword, and additionally prefixing `Also,` is redundant. That makes steps 2, 5 and 6 correct and steps 1 and 3 wrong.
- `Also,` is a coordination marker orthogonal to relation naming, required whenever a sibling follows another sibling. That makes steps 1 and 3 correct and steps 2, 5 and 6 wrong.

The gate currently holds both positions and alternates between them by write.

---

## 5. True positives, for calibration

These were correct, and two of them I wrongly dismissed in chat at the time.

### 5a — comma-joined fact chains, correctly blocked

Nine issues on one write, all sound. Two representative:

```
REJECTED — TSR gate, 9 issues. Revise and resubmit.

BLOCK  L12  "Plus and minus, which bind between digits"
  rule   "A period, comma, colon, or dash joining two facts or phrases is the signal to split nodes."
  problem  L12 joins two facts with a comma: 'Plus and minus' and 'which bind between digits' should be separate nodes.
  fix      Split into: 'Plus and minus' as the node, with 'Bind between digits' as a child node

BLOCK  L57  "super, a superscript variant, which is why superscript ordinals fold"
  rule   "A period, comma, colon, or dash joining two facts or phrases is the signal to split nodes."
  problem  L57 joins two facts with a comma: 'super, a superscript variant' and 'which is why superscript ordinals fold' should be separate nodes.
  fix      Split into: 'super, a superscript variant' as the node, with 'Why the superscript ordinals fold' as a child node
```

Both fixes were executable, correct, and improved the result.

### 5b — collapsed enumeration members (I dismissed this wrongly)

```
ADVISE  L61  "initial, medial, final, isolated"
  problem  L61 opens with 'initial, medial, final, isolated' as a comma-joined list of four forms, but the caller's attestation claims every comma-joined pair was split. This line joins four facts with commas and should be split into separate nodes.
  fix      Split L61 into four separate nodes: 'initial, the Arabic presentation form', 'medial, the Arabic presentation form', 'final, the Arabic presentation form', 'isolated, the Arabic presentation form', each as a sibling under L56.

ADVISE  L119  "Below, below-left, below-right, left, right, above-left, above, above-right"
  problem  L119 ... joins eight facts with commas and should be split into separate nodes.
  fix      Split L119 into eight separate nodes, each naming one attachment position as a sibling under L118.
```

The gate is right and I was wrong to overrule it. `<initial>`, `<medial>`, `<final>` and `<isolated>` are four distinct `Decomposition_Type` tags. Every other tag in that same list — `font`, `noBreak`, `circle`, `super`, `sub`, `vertical`, `wide`, `narrow`, `small`, `square`, `fraction`, `compat` — got its own node. So the collapse was an internal consistency failure in a list whose whole purpose is one node per value, not merely a TSR breach.

My defence in chat was that they were "one contiguous set serving a single purpose". Contiguity in the source file is not sameness of fact.

The same applies to the eight `Canonical_Combining_Class` attachment positions at L119.

**These are data defects still present in the tree** at `685h351MtQ9-` (Decomposition_Type, child `o4hPStKFMgSZ`) and `DMewL3zv7mWM` (Canonical_Combining_Class, child `v5uBUs4tSS4N`), and want fixing regardless of what happens to the gate.

### 5c — duplicate detection against existing storage

```
ADVISE  L2  "Also, this is the single column to add if only one is wanted"
  rule   "A colon is cataphoric; what follows unpacks this node."
  problem  Line 2 opens with 'Also, this is the single column to add if only one is wanted', but the existing graph already contains a node at ^dMuExJ6VKzbt with nearly identical content ('So it is the one column to add if only one is wanted'). This appears to duplicate rather than reference existing structure.
  fix      Replace L2 with a reference to the existing node, or remove L2 entirely if the existing child at ^dMuExJ6VKzbt already serves this purpose in the graph.
```

Correct, and genuinely valuable — it caught a duplicate I could not see, by reading storage rather than the draft.

**Note the fix format**: two alternates, both executable, with the condition for choosing between them stated. This is the shape the fixes in sections 1 and 3 needed and did not have. The capability is already present in the gate; it is simply not applied to register ambiguity.

---

## 6. Commentary — why the list-versus-assertion distinction failed here

The gate normally makes this distinction correctly and in both directions. It asks for relational headwords on follow-on assertions, and it asks for sub-noding on lists of facts. Section 5a is the second behaviour working exactly as intended. So the section 1 failure is not a missing concept. It is a misclassification, and the interesting question is what made these particular siblings classify as assertions.

### Hypothesis A — the classifier keys on leaf siblings

In section 5a the flagged siblings are leaves: bare facts with no children. In section 1 the flagged siblings each head a subtree — `Letters` has five children, `Marks` has three, `Word_Break` has nineteen.

If list detection keys on runs of leaf siblings, then a list whose members are themselves subtrees never matches the list pattern, and falls through to the default assertion-sequence handling. That fits every observed case: leaf enumerations were handled correctly, subtree enumerations were not.

It would also explain why the value nodes *inside* `General_Category` — `Lu, uppercase letter`, `Ll, lowercase letter` and so on — drew no headword complaints at all, despite being the most obviously list-shaped content in the entire write. They are leaves.

### Hypothesis B — the input carries no register signal

`import_tana_paste_enhanced` takes `content` plus four attestations. Nothing in that payload distinguishes *reference material* from *argued prose*. The `structure` attestation describes what the author did; it does not declare what kind of thing the content is.

The two registers want opposite treatment of the same shape:

- **Argued prose.** Sibling assertions build a case, and a reader needs to know how each relates to the last. Headwords are load-bearing.
- **Reference enumeration.** Siblings are coordinate members of a set. Their relation is membership and nothing else, already carried by the shared parent. A headword adds noise and, when it lands in a node name, corrupts every inbound link.

Absent a signal, the gate must guess, and it appears to default to prose.

### Suggested remedy — alternates in the fix field when the register is ambiguous

The remedy Justin proposed is more robust than either a classifier improvement or a register flag, because it does not require the gate to be right — only to be honest about what it does not know.

When the gate cannot determine the register from the draft, the `fix` field should carry both branches with the condition for choosing between them, rather than one branch stated as though settled. Section 5c already does this. Section 1 should have read:

```
ADVISE  L14  "Marks"
  rule   "Follow-on sibling nodes should open with a headword naming the relation."
  problem  L14 follows 'Letters' as a sibling with no relational headword. This is a
           defect if these siblings are sequential assertions, and correct as written
           if they are coordinate members of an enumeration. The draft does not
           determine which.
  fix      If sequential assertions:
             Also, Marks
           If coordinate enumeration members:
             leave as written; the shared parent already carries the relation.
```

This has three properties the current output lacks:

- It is **honest about ambiguity** rather than asserting a single reading.
- It **cannot induce the leaked-headword defect**, because the do-nothing branch is visible.
- It **surfaces the register question to the author**, who does know the answer, instead of resolving it silently in the gate.

The same shape applies to section 3, where the ambiguity is prose-versus-identifier, and to section 2, where the ambiguity is whether a description should be allowed one joining mark.

### On agent compliance

The gate is only half of this. I complied with the headword advice repeatedly without asking whether a reference enumeration was the right register for that rule, and that compliance is what created the leaked-title defect in the first place. Advice arriving in a consistent format, over many consecutive writes, is persuasive out of proportion to its correctness.

A do-nothing branch in the fix field would have prompted the question. So would an explicit note that a piece of advice is register-dependent. Both put the decision where the knowledge is.

---

## 7. Defects still present in the tree

Listed for the working session, separate from gate changes.

- **Leaked `Also,` prefixes on value-list container names** — `O8-dcWQ5fOyM`, `kkqBMA_YRWDz`, `6mHqwppM2Wb3`, `b9wQw13Vb8oU`, `ml7HJtOj92-7`. Three already fixed (`ftNWDvpvRrpo`, `MlMR1vjfsaDS`, `IoNkFara4RQ-`).
- **Leaked `Also,` prefixes on nine section headings** in the property reference — `-05ibrPl1BLj`, `_K3kYGVmfPCK`, `cIvpePIdx27k`, `ZY5anIKUy8gV`, `fcFG0fHCaprX`, `yDKxid5r75mz`, `slcxOAKNB-CY`, `ELIClFomukTP`, `mMfgS_m_M2HW`.
- **Collapsed enumeration members**, per section 5b — `o4hPStKFMgSZ` (four Arabic presentation-form tags) and `v5uBUs4tSS4N` (eight attachment positions).
- **Redundant scope nodes** now duplicating the descriptions added to their parents — `75TYkb-KfRqY`, `sSwIeShtYHuQ`.
- **Descriptions restating their node names** rather than continuing from them, per section 2.
- **Three assessments naming a property in prose** where a reference now exists as a sibling — on `yB19cKeYFxrk`, `jIecMIAYd0jd`, `twKSMxht-0GD`.
- **Eight nodes opening with a definite article** against fragment register — `zXZVlAXNH5o8`, `aCXdTWJFYE7s`, `JN4F6JBbpwgZ`, `PJ6jsnM4S6PG`, `GuofQuk-Z_8x`, `NKU3jSJmyU-B`, `9mFxTUoMUrYC`, `P9vjFJ77LmRw`.
