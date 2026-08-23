"""The language server, driven over real stdio rather than by calling handlers.

``test_lsp_features`` covers what the features mean; this covers the one thing
that layer deliberately cannot — that the translation into protocol types is
right and the server actually converses. So it speaks LSP down a pipe to a real
subprocess, which is what an editor does.

Kept small on purpose. Every question that can be asked of ``lsp_features``
directly is asked there, where it costs no subprocess.
"""

import json
import subprocess
import sys

import pytest

from examples import build

pytest.importorskip("pygls", reason="the language server is optional")

TREE = [
    (1, "node", "Release notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "The change"),
    (3, "node", "Config keys moved"),
]

TIMEOUT = 60


def frame(message: dict) -> bytes:
    body = json.dumps(message).encode()
    return b"Content-Length: %d\r\n\r\n%s" % (len(body), body)


def converse(source: str, *requests: dict) -> list[dict]:
    """Open a document, ask for things, and collect everything the server says."""
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"processId": None, "rootUri": None, "capabilities": {}}},
        {"jsonrpc": "2.0", "method": "initialized", "params": {}},
        {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
            "textDocument": {"uri": "file:///t.mr", "languageId": "markright",
                             "version": 1, "text": source}}},
        *requests,
        {"jsonrpc": "2.0", "id": 99, "method": "shutdown", "params": None},
        {"jsonrpc": "2.0", "method": "exit", "params": None},
    ]
    finished = subprocess.run(
        [sys.executable, "lsp_server.py"],
        input=b"".join(frame(m) for m in messages),
        capture_output=True, timeout=TIMEOUT,
    )
    assert not finished.stderr, finished.stderr.decode()

    replies = []
    for part in finished.stdout.decode().split("Content-Length: ")[1:]:
        replies.append(json.loads(part.split("\r\n\r\n", 1)[1]))
    return replies


def ask(method: str, request_id: int = 2) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method,
            "params": {"textDocument": {"uri": "file:///t.mr"}}}


def result(replies: list[dict], request_id: int = 2):
    return next(r["result"] for r in replies if r.get("id") == request_id)


def diagnostics(replies: list[dict]) -> list[dict]:
    published = [r for r in replies
                 if r.get("method") == "textDocument/publishDiagnostics"]
    assert published, "the server never published diagnostics"
    return published[-1]["params"]["diagnostics"]


def test_the_server_starts_and_completes_a_handshake():
    replies = converse(build(TREE))
    assert result(replies, 1)["capabilities"]


def test_opening_a_clean_document_publishes_an_empty_list():
    """An empty list rather than no message at all — that is how a client is told
    to clear the underlines it was showing before."""
    assert diagnostics(converse(build(TREE))) == []


def test_a_document_with_no_header_is_underlined_as_an_error():
    found = diagnostics(converse("┋ ━ Orphan"))
    assert [d["code"] for d in found] == ["MR001"]
    assert found[0]["severity"] == 1
    assert found[0]["source"] == "markright"
    assert found[0]["range"]["start"]["line"] == 0


def test_the_outline_comes_back_nested():
    [root] = result(converse(build(TREE), ask("textDocument/documentSymbol")))
    assert root["name"] == "Release notes"
    assert [c["name"] for c in root["children"]] == ["⸋ $heading", "The change"]
    assert root["children"][1]["children"][0]["name"] == "Config keys moved"


def test_folding_ranges_come_back_for_nodes_with_subtrees():
    folds = result(converse(build(TREE), ask("textDocument/foldingRange")))
    assert folds
    for fold in folds:
        assert fold["endLine"] > fold["startLine"]


def test_an_edit_republishes_diagnostics():
    """The underline has to follow the text, not the last save."""
    edit = {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {
        "textDocument": {"uri": "file:///t.mr", "version": 2},
        "contentChanges": [{"text": "┋ ━ Orphan"}]}}
    found = diagnostics(converse(build(TREE), edit))
    assert [d["code"] for d in found] == ["MR001"]


def ask_at(method: str, line: int, character: int, request_id: int = 2) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": {
        "textDocument": {"uri": "file:///t.mr"},
        "position": {"line": line, "character": character}}}


def test_semantic_tokens_come_back_delta_encoded():
    """Five integers per token, each position stated as a difference from the
    one before. Decoding them here is the only way to know the encoder is right."""
    text = build(TREE)
    data = result(converse(text, ask("textDocument/semanticTokens/full")))["data"]
    assert data and len(data) % 5 == 0

    line = start = 0
    decoded = []
    for i in range(0, len(data), 5):
        delta_line, delta_start, length, kind, _ = data[i:i + 5]
        line += delta_line
        start = delta_start if delta_line else start + delta_start
        assert length > 0
        decoded.append((line, start, length, kind))

    # Absolute again, it has to match what the feature layer produced directly.
    import lsp_features
    assert decoded == [(t.line, t.start, t.length, t.type)
                       for t in lsp_features.tokens(text)]


def test_tokens_never_overlap_once_decoded():
    """The protocol requires it, and MarkRight's crossing spans are exactly what
    would break it if painting were not doing its job."""
    text = build(TREE[:1] + [(1, "node", "⸤a ⹙b⸥ c⹚")])
    data = result(converse(text, ask("textDocument/semanticTokens/full")))["data"]
    line = start = end = 0
    for i in range(0, len(data), 5):
        delta_line, delta_start, length, _, _ = data[i:i + 5]
        if delta_line:
            line, start, end = line + delta_line, delta_start, 0
        else:
            start += delta_start
        assert start >= end
        end = start + length


def test_hovering_a_sigil_answers_with_markdown():
    text = build(TREE)
    raw = text.split("\n")[2]
    found = result(converse(text, ask_at("textDocument/hover", 2, raw.index("⸋"))))
    assert found["contents"]["kind"] == "markdown"
    assert "Internal attribute" in found["contents"]["value"]
    assert found["range"]["start"]["line"] == 2


def test_hovering_nothing_in_particular_answers_null():
    text = build(TREE)
    raw = text.split("\n")[1]
    assert result(converse(text, ask_at("textDocument/hover", 1, raw.index("Release")))) is None


def edits_of(reply: dict) -> list[dict]:
    return reply["result"] if isinstance(reply.get("result"), list) else []


def test_pressing_enter_asks_for_the_next_rail():
    """Sent as on-type formatting, which is how an editor asks what a newline
    should become."""
    text = build(TREE) + "\n"
    request = {"jsonrpc": "2.0", "id": 2, "method": "textDocument/onTypeFormatting",
               "params": {"textDocument": {"uri": "file:///t.mr"},
                          "position": {"line": len(text.split("\n")) - 1, "character": 0},
                          "ch": "\n", "options": {"tabSize": 4, "insertSpaces": True}}}
    [edit] = result(converse(text, request))
    assert edit["newText"].startswith("┋")


def test_completion_offers_snippets_with_both_delimiters():
    text = build(TREE)
    raw = text.split("\n")[1]
    request = {"jsonrpc": "2.0", "id": 2, "method": "textDocument/completion",
               "params": {"textDocument": {"uri": "file:///t.mr"},
                          "position": {"line": 1, "character": len(raw)},
                          "context": {"triggerKind": 1}}}
    items = result(converse(text, request))["items"]
    bold = next(i for i in items if i["label"] == "bold")
    assert bold["insertText"] == "⸢$0⸣"
    assert bold["insertTextFormat"] == 2          # snippet


def test_a_quick_fix_comes_back_as_a_workspace_edit():
    text = "┋ ━ Orphan"                  # no version header
    request = {"jsonrpc": "2.0", "id": 2, "method": "textDocument/codeAction",
               "params": {"textDocument": {"uri": "file:///t.mr"},
                          "range": {"start": {"line": 0, "character": 0},
                                    "end": {"line": 0, "character": 0}},
                          "context": {"diagnostics": []}}}
    actions = result(converse(text, request))
    titles = [a["title"] for a in actions]
    assert "Add the version header" in titles
    fix = next(a for a in actions if a["title"] == "Add the version header")
    assert fix["kind"] == "quickfix"
    assert fix["edit"]["changes"]["file:///t.mr"]


def test_formatting_canonicalises_the_document():
    text = build(TREE[:1]) + "\n┊ ━ light rail, heavy marker"
    request = {"jsonrpc": "2.0", "id": 2, "method": "textDocument/formatting",
               "params": {"textDocument": {"uri": "file:///t.mr"},
                          "options": {"tabSize": 4, "insertSpaces": True}}}
    [edit] = result(converse(text, request))
    assert edit["newText"].startswith("┋")


def test_formatting_a_canonical_document_asks_for_no_edits():
    request = {"jsonrpc": "2.0", "id": 2, "method": "textDocument/formatting",
               "params": {"textDocument": {"uri": "file:///t.mr"},
                          "options": {"tabSize": 4, "insertSpaces": True}}}
    assert result(converse(build(TREE), request)) == []


def test_a_command_pushes_its_edit_back_to_the_client():
    """A command returns no text of its own — it asks the editor to apply a
    change, so it lands in the undo history as one step."""
    text = build(TREE)
    raw = text.split("\n")[1]
    start = raw.index("Release") + 1
    request = {"jsonrpc": "2.0", "id": 2, "method": "workspace/executeCommand",
               "params": {"command": "markright.surround",
                          "arguments": ["file:///t.mr", 2, start, start + 7, "bold"]}}
    replies = converse(text, request)
    applied = [r for r in replies if r.get("method") == "workspace/applyEdit"]
    assert applied, "the server never asked the client to apply an edit"
    [edit] = applied[0]["params"]["edit"]["changes"]["file:///t.mr"]
    assert edit["newText"] == "⸢Release⸣"
