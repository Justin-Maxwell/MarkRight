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

## The command line

`cli.py` is the front door. Which language a file is written in is detected
from its content, not its extension — no extension for MarkRight is settled —
so the direction is rarely worth stating.

```bash
python3 cli.py convert notes.mr -o notes.md
```

| | |
|---|---|
| `cli.py convert FILE` | transpile to the other language. `-o` writes a file, `-` reads stdin |
| `cli.py convert FILE --to md` | force the target. Naming the language it already is means normalise: across and back |
| `cli.py lint FILE...` | report on a document, `line:column` and what it is about. `--severity` raises the floor, `--strict` fails on anything reported, `--markdown-hazards` adds what the writer escapes |
| `cli.py check FILE` | round-trip it twice and diff what changed |

A converted document goes to stdout and its warnings to stderr, so a redirect
writes a clean file and still says what it lost. `check` runs two passes
because the property is idempotence and not byte identity: the first pass may
canonicalise, and only a second one changing something again is a defect.

## The scripts

| | |
|---|---|
| `python3 preview.py` | writes `preview.html` — source, emitted Markdown, rendered, side by side |
| `python3 roundtrip.py` | the worked examples, both directions |
| `python3 lint.py FILE` | lint a MarkRight document |
| `python3 renderers.py 'TEXT'` | render one Markdown string through every implementation installed |
| `python3 separator_probe.py` | regenerate the delimiter-separator probe document |
| `python3 compose.py > markright.XCompose` | regenerate the compose sequences |
| `python3 lsp_server.py` | the language server, speaking LSP over stdin and stdout |

## Editing MarkRight

`lsp_server.py` is a language server, so the editor support targets no editor.
The parser, the linter and the transpiler are already Python; writing them again
in TypeScript for VS Code and again in Lua for Neovim would put the language's
meaning in three places free to disagree. One server over stdio gives every
editor the same answers.

| | |
|---|---|
| diagnostics | everything `lint.py` reports, republished on every keystroke |
| document symbols | the outline, which is the node tree — no heading levels to infer nesting from |
| folding ranges | every node that has a subtree |
| semantic tokens | highlighting from the parser, not from a grammar |
| hover | what the glyph under the cursor is |

Highlighting is the feature that most repays serving no editor. The alternative
is a TextMate grammar for VS Code and a Tree-sitter grammar for Neovim, each a
second, regex-shaped approximation of a language whose real definition is a few
modules away — and each free to disagree with it, and with the other, about
exactly the crossing spans and escape runs that are hardest to get right. Here
the highlighter and the transpiler read the same tables and the same scan, and
`test_lsp_features.py` asserts they still agree about what a span is.

Hover earns its place in a language written in glyphs. Every other markup has a
name a reader can say and search for; `⸆` and `┅` have to be looked up, and not
having to open a second window to do it is most of what a language server is for.

Point any LSP client at `python3 lsp_server.py`. The features live in
`lsp_features.py` for reading a document and `lsp_edits.py` for changing one,
and neither imports a protocol library — so what a fold, an outline entry or a
quick fix *means* is a unit test rather than a session with an editor attached.

### Assistance

MarkRight cannot be typed. The rail is Box Drawing, the markers are Box Drawing,
the separators are EM and EN spaces, and every inline delimiter is a Unicode
pair. None of it is on a keyboard, so a linter reporting a wrong separator is no
use to a writer with no way to produce the right one. The assistance is not a
convenience layer over a usable language — it is what makes the language usable
by hand.

| | |
|---|---|
| Enter | opens the next line already railed, at the same depth. On an empty node it steps out instead, the way Enter leaves a list |
| completion | `\` for delimiter pairs and sigils, `$` for the keyword vocabulary. ASCII triggers, because that is what a keyboard has |
| quick fixes | for the mechanical findings — separators, rail weight, `━` against `┅`, a keyword nearly spelled, a link with no expansion |
| format | canonicalises separators and rail weight, and never touches text |
| re-wrap | folds node text onto `╰` continuations at a column |
| commands | surround, indent and outdent, add a reference, make a code block |

Two boundaries are deliberate. **Formatting never changes what a document says**,
which is what makes it safe on save; re-wrapping is a separate command because
re-flowing prose is a change a writer should ask for. And **a fix is only offered
where there is exactly one right answer** — which sigil you meant or what an
empty node should say stays a diagnostic, because a quick fix that guesses gets
accepted without being read.

Wrapping is a document operation rather than a display setting because `╰`
already exists for it. A soft break is convenience wrapping the format
understands: the text either side is the same node's text, and a round trip
joins it back. The editor never has to fake a hanging indent — the document says
where the line broke.

### Compose keys

`compose.py` emits the MarkRight block of a `~/.XCompose` file. The language
server helps inside an editor that speaks LSP; a compose key helps everywhere
else — a shell, a browser, a chat window — so both exist and neither covers the
other's ground.

`markright.XCompose` is the file to use. Include it from your own rather than
copying it, so a change arrives with a pull:

```
include "%H/path/to/MarkRight/markright.XCompose"
```

```bash
xkbcli compile-compose --file ~/.XCompose      # reports a shadowed sequence
```

`[]x` wraps text in a pair, `]x` opens a line with one `]` per depth level. Every
line prefix carries both mandatory separators, and a metanode has no depth-1
binding because one there would annotate nothing — the linter reports it as
MR011, and a key that can only produce a wrong line is a way to be wrong faster.

The file is generated by `compose.py` and committed, and a test asserts it is
exactly what the generator produces — so it stays directly readable and usable
while remaining a single source of truth.

Both halves earn their place. Committing the file matters because a compose file
is a format in its own right: shipping only a program that can print one would
make every reader run it before they could read it. Checking it matters because
that, and not generating, is what prevents drift — the hand-written block this
replaces went stale because nothing compared it to anything. Its inline pairs
were still exactly right; its line markers bound a marker set two schemes out of
date; its comment described the separator rule from before separators were
mandatory. Nothing announced either.

Generating rather than hand-maintaining then buys two smaller things: a glyph
added to `markright.py` with no input method fails a test, and the separators
never have to be typed by hand — EM and EN are invisible in the file, and a
mistake between them would look like nothing at all.

## The VS Code extension

`vscode/` is a shim, and thin on purpose. Everything about what MarkRight means
lives in the server, so the extension holds no glyph tables and no rules: each
command sends a selection to the server and applies the edit it sends back.
What is left is only what LSP cannot express — which keys are bound, and how the
client soft-wraps on screen.

```bash
cd vscode && npm install && npm run compile     # npm run package for a .vsix
```

Then open the repository in VS Code and run the extension (F5). It activates on
`.mr` and `.markright`, and finds `lsp_server.py` beside itself; point
`markright.server.path` elsewhere if it lives somewhere else.

| | |
|---|---|
| `ctrl+b` `ctrl+i` `ctrl+u` `ctrl+shift+h` | bold, italic, underline, highlight — toggling, so twice is undo |
| `tab` / `shift+tab` | indent and outdent, keeping a selected subtree's shape |
| `ctrl+shift+l` | turn the selection into a link and stub its expansion |
| `MarkRight: Re-wrap` | fold at `markright.wrapColumn` |

The extension's command ids differ from the server's on purpose.
`vscode-languageclient` registers every command the server advertises under the
same id, so a shared one is a duplicate registration — it throws, and takes
activation down with it. The server keeps the plain names, being its
editor-agnostic API; the extension's are named for what a person is doing.
`test_vscode.py` asks the running server what it advertises and fails if the two
sets ever meet again.

The extension also sets `editor.wordWrap` and turns off VS Code's ambiguous- and
invisible-character highlighting for MarkRight files, which would otherwise flag
every rail glyph and every EM space in the document.

Soft wrapping on screen is the half that stays editor-specific. LSP has no way
to say how a client wraps a line, so `editor.wordWrap` and `wrappingIndent` are
set here as language defaults, while re-wrapping the document itself — which the
format can express, with `╰` — stays in the server where every editor reaches it.


Hypothesis example counts come from profiles in `conftest.py`:

```bash
HYPOTHESIS_PROFILE=thorough python3 -m pytest -q
```

## The modules

| | |
|---|---|
| `cli.py` | convert, lint and check, from a shell |
| `markright.py` | line grammar, rail, markers, inline spans. Depends on nothing. |
| `to_markdown.Options` | transpiler switches; see the mapping document §1 |
| `to_markdown.py` | MarkRight → GFM |
| `from_markdown.py` | GFM → MarkRight, over markdown-it-py |
| `hazards.py` | which characters Markdown would read as markup. The writer escapes them, the linter reports them |
| `lint.py` | reports on a document, never rejects one |
| `renderers.py` | one Markdown string through every implementation on the machine |
| `lsp_features.py` | reading a document: diagnostics, outline, folding, highlighting, hover. No protocol library |
| `lsp_edits.py` | changing one: the rail on Enter, fixes, completion, wrapping. No protocol library |
| `lsp_server.py` | the LSP glue over both, and nothing else |
| `compose.py` | generates `markright.XCompose`, and the test that keeps it honest |
| `vscode/` | the VS Code shim: keybindings and wrap settings, no language knowledge |

## The documents

| | |
|---|---|
| `markright-glyph-spec.md` | the rail, the five markers, the separators, the line grammar |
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
