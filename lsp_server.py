"""A language server for MarkRight, for any editor that speaks LSP.

Targeting no editor is the design, not a stage on the way to targeting one. The
parser, the linter and the transpiler are all Python already, and reimplementing
any of them in TypeScript for VS Code and again in Lua for Neovim would put the
language's meaning in three places that could disagree. One server over stdio
means every editor gets the same answers, and a fix reaches all of them.

What lives here is only translation: pygls types in, ``lsp_features`` dataclasses
out, and back. Every decision about what a construct *means* is in that module,
which imports nothing from this one.

The features are the ones that are genuinely editor-agnostic — diagnostics, an
outline, folding, highlighting and hover. The line-start and line-length behaviours that shape soft
wrapping are editor-specific by nature: LSP has no concept of how a client wraps
a line, and each editor exposes it through its own settings rather than through
the protocol. Those belong in thin per-editor shims, once there is an editor.

Run it as ``python3 lsp_server.py`` and speak LSP over stdin and stdout.
"""

from lsprotocol import types

from pygls.lsp.server import LanguageServer

import lsp_edits as edits
import lsp_features as features

SERVER = LanguageServer("markright", "0.1.0")


def _position(position: features.Position) -> types.Position:
    return types.Position(line=position.line, character=position.character)


def _range(span: features.Range) -> types.Range:
    return types.Range(start=_position(span.start), end=_position(span.end))


def _source(uri: str) -> str:
    return SERVER.workspace.get_text_document(uri).source


def _publish(uri: str) -> None:
    """Re-lint a document and send what it says.

    Sent on every change rather than on save. The linter runs over a document
    the size anyone writes by hand in well under the pause between keystrokes,
    so there is nothing to gain by debouncing it and a stale underline to lose.
    """
    found = [
        types.Diagnostic(
            range=_range(diagnostic.range),
            severity=types.DiagnosticSeverity(diagnostic.severity),
            message=diagnostic.message,
            code=diagnostic.code,
            source="markright",
        )
        for diagnostic in features.diagnostics(_source(uri))
    ]
    SERVER.text_document_publish_diagnostics(
        types.PublishDiagnosticsParams(uri=uri, diagnostics=found)
    )


@SERVER.feature(types.TEXT_DOCUMENT_DID_OPEN)
def did_open(params: types.DidOpenTextDocumentParams) -> None:
    _publish(params.text_document.uri)


@SERVER.feature(types.TEXT_DOCUMENT_DID_CHANGE)
def did_change(params: types.DidChangeTextDocumentParams) -> None:
    _publish(params.text_document.uri)


@SERVER.feature(types.TEXT_DOCUMENT_DID_SAVE)
def did_save(params: types.DidSaveTextDocumentParams) -> None:
    _publish(params.text_document.uri)


def _symbol(symbol: features.Symbol) -> types.DocumentSymbol:
    return types.DocumentSymbol(
        name=symbol.name,
        kind=types.SymbolKind(symbol.kind),
        range=_range(symbol.range),
        selection_range=_range(symbol.selection),
        detail=symbol.detail or None,
        children=[_symbol(child) for child in symbol.children],
    )


@SERVER.feature(types.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
def document_symbol(
    params: types.DocumentSymbolParams,
) -> list[types.DocumentSymbol]:
    return [_symbol(s) for s in features.symbols(_source(params.text_document.uri))]


@SERVER.feature(types.TEXT_DOCUMENT_FOLDING_RANGE)
def folding_range(params: types.FoldingRangeParams) -> list[types.FoldingRange]:
    return [
        types.FoldingRange(start_line=fold.start_line, end_line=fold.end_line)
        for fold in features.folding(_source(params.text_document.uri))
    ]


# --- assistive editing -------------------------------------------------------


def _convert(source: str, found: list[edits.Edit]) -> list[types.TextEdit]:
    """Edit dataclasses to protocol edits, converting columns to UTF-16.

    The same conversion ``lsp_features`` does for a diagnostic, and for the same
    reason: every glyph MarkRight is built from is outside ASCII.
    """
    lines = source.split("\n")

    def column(number: int, at: int) -> int:
        raw = lines[number - 1] if 0 < number <= len(lines) else ""
        return features.utf16_len(raw[:at - 1])

    return [
        types.TextEdit(
            range=types.Range(
                start=types.Position(line=edit.line - 1,
                                     character=column(edit.line, edit.start)),
                end=types.Position(line=edit.end_line - 1,
                                   character=column(edit.end_line, edit.end)),
            ),
            new_text=edit.text,
        )
        for edit in found
    ]


@SERVER.feature(
    types.TEXT_DOCUMENT_ON_TYPE_FORMATTING,
    types.DocumentOnTypeFormattingOptions(first_trigger_character="\n"),
)
def on_type_formatting(
    params: types.DocumentOnTypeFormattingParams,
) -> list[types.TextEdit]:
    """Pressing Enter opens the next line already railed.

    The one automation without which the language cannot be typed at all: every
    line begins with glyphs that are not on a keyboard, so a new line that
    arrives empty is a new line the writer cannot start.
    """
    source = _source(params.text_document.uri)
    return _convert(source, edits.continue_line(source, params.position.line + 1))


@SERVER.feature(
    types.TEXT_DOCUMENT_COMPLETION,
    types.CompletionOptions(trigger_characters=[edits.TRIGGER, "$"]),
)
def completion(params: types.CompletionParams) -> types.CompletionList:
    source = _source(params.text_document.uri)
    offered = edits.completions(
        source, params.position.line + 1, params.position.character
    )
    return types.CompletionList(is_incomplete=False, items=[
        types.CompletionItem(
            label=item.label,
            detail=item.detail,
            documentation=item.documentation or None,
            insert_text=item.insert,
            insert_text_format=types.InsertTextFormat.Snippet,
            kind=types.CompletionItemKind.Snippet,
            # The trigger is typed and then replaced, so it does not survive as
            # a stray backslash in the text.
            filter_text=edits.TRIGGER + item.label,
        )
        for item in offered
    ])


@SERVER.feature(types.TEXT_DOCUMENT_CODE_ACTION)
def code_action(params: types.CodeActionParams) -> list[types.CodeAction]:
    """Quick fixes for the findings on the lines the cursor covers."""
    uri = params.text_document.uri
    source = _source(uri)
    seen, actions = set(), []
    for line in range(params.range.start.line + 1, params.range.end.line + 2):
        for fix in edits.fixes(source, line):
            if (fix.title, line) in seen:
                continue
            seen.add((fix.title, line))
            actions.append(types.CodeAction(
                title=fix.title,
                kind=types.CodeActionKind.QuickFix,
                diagnostics=None,
                edit=types.WorkspaceEdit(
                    changes={uri: _convert(source, list(fix.edits))}
                ),
            ))
    return actions


@SERVER.feature(types.TEXT_DOCUMENT_FORMATTING)
def formatting(params: types.DocumentFormattingParams) -> list[types.TextEdit]:
    """Canonicalise separators and rail weights, and nothing else.

    Safe to run on save precisely because it never touches text. Wrapping is a
    separate command rather than part of this: re-flowing prose is a change to
    the document a writer should ask for, not one that happens while they save.
    """
    source = _source(params.text_document.uri)
    return _convert(source, edits.canonicalise(source))


COMMANDS = {
    "markright.surround": "Surround the selection with a delimiter pair",
    "markright.reindent": "Move the selected lines in or out one level",
    "markright.rewrap": "Re-flow node text across ╰ continuations",
    "markright.addReference": "Turn the selection into a link and stub its expansion",
    "markright.addCodeBlock": "Declare the node a fenced code block",
}


@SERVER.command("markright.surround")
def command_surround(uri: str, line: int, start: int, end: int, kind: str) -> None:
    source = _source(uri)
    raw = source.split("\n")[line - 1]
    _edit(uri, source, [edits.Edit(line, start, line, end,
                                   edits.surround(raw[start - 1:end - 1], kind))])


@SERVER.command("markright.reindent")
def command_reindent(uri: str, first: int, last: int, by: int) -> None:
    source = _source(uri)
    _edit(uri, source, edits.reindent(source, first, last, by))


@SERVER.command("markright.rewrap")
def command_rewrap(uri: str, width: int) -> None:
    source = _source(uri)
    _edit(uri, source, edits.rewrap(source, width))


@SERVER.command("markright.addReference")
def command_add_reference(uri: str, line: int, start: int, end: int) -> None:
    source = _source(uri)
    _edit(uri, source, edits.add_reference(source, line, start, end))


@SERVER.command("markright.addCodeBlock")
def command_add_code_block(uri: str, line: int) -> None:
    source = _source(uri)
    _edit(uri, source, edits.add_code_block(source, line))


def _edit(uri: str, source: str, found: list[edits.Edit]) -> None:
    """Push an edit back to the client, which is how a command changes a document.

    A command returns no text of its own — it asks the editor to apply a change,
    so the edit lands in the undo history as one step the writer can take back.
    """
    if not found:
        return
    SERVER.workspace_apply_edit(types.ApplyWorkspaceEditParams(
        edit=types.WorkspaceEdit(changes={uri: _convert(source, found)})
    ))


LEGEND = types.SemanticTokensLegend(
    token_types=features.TOKEN_TYPES, token_modifiers=[]
)


@SERVER.feature(types.TEXT_DOCUMENT_SEMANTIC_TOKENS_FULL, LEGEND)
def semantic_tokens(params: types.SemanticTokensParams) -> types.SemanticTokens:
    """Highlighting, delta-encoded the way the protocol asks for it.

    Five integers per token, each line and column stated as a difference from
    the token before rather than absolutely — a wire format built for documents
    with far more tokens than a hand-written one has. ``lsp_features`` produces
    them absolute, because that is what is readable and testable, and the
    encoding happens here where the rest of the protocol lives.
    """
    data: list[int] = []
    previous_line = previous_start = 0
    for token in features.tokens(_source(params.text_document.uri)):
        same_line = token.line == previous_line
        data.extend([
            token.line - previous_line,
            token.start - previous_start if same_line else token.start,
            token.length,
            token.type,
            0,                                  # no modifiers in the legend
        ])
        previous_line, previous_start = token.line, token.start
    return types.SemanticTokens(data=data)


@SERVER.feature(types.TEXT_DOCUMENT_HOVER)
def hover(params: types.HoverParams) -> types.Hover | None:
    found = features.hover(
        _source(params.text_document.uri),
        params.position.line,
        params.position.character,
    )
    if found is None:
        return None
    return types.Hover(
        contents=types.MarkupContent(
            kind=types.MarkupKind.Markdown, value=found.contents
        ),
        range=_range(found.range),
    )


def main() -> None:
    SERVER.start_io()


if __name__ == "__main__":
    main()
