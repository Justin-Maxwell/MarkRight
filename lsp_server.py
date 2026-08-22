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
outline, folding. The line-start and line-length behaviours that shape soft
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


def main() -> None:
    SERVER.start_io()


if __name__ == "__main__":
    main()
