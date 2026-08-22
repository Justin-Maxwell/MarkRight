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
