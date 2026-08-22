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
