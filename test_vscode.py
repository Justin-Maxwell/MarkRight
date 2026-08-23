"""The VS Code shim's manifest, checked against the server it drives.

Nothing here launches VS Code. These are the questions that can be answered by
reading the manifest beside the server's own capabilities, and they are worth
answering because the failures they catch all happen at activation — where the
symptom is an extension that silently does nothing, and the cause is a line in a
JSON file no compiler reads.

The first test is the one that earns the file. vscode-languageclient registers
every command the server advertises as a VS Code command of the same id, so an
extension command sharing an id is a duplicate registration; it throws, and takes
activation down with it. Three of them did.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
VSCODE = HERE / "vscode"

pytestmark = pytest.mark.skipif(not VSCODE.exists(), reason="no VS Code shim")


def manifest() -> dict:
    return json.loads((VSCODE / "package.json").read_text(encoding="utf-8"))


def source() -> str:
    return (VSCODE / "src" / "extension.ts").read_text(encoding="utf-8")


def registered() -> set[str]:
    """Command ids the extension registers at runtime."""
    return set(re.findall(r"commands\.registerCommand\(\s*'([^']+)'", source()))


def declared() -> set[str]:
    return {entry["command"] for entry in manifest()["contributes"]["commands"]}


def server_commands() -> set[str]:
    """What the server advertises, asked of the server rather than assumed."""
    def frame(message: dict) -> bytes:
        body = json.dumps(message).encode()
        return b"Content-Length: %d\r\n\r\n%s" % (len(body), body)

    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"processId": None, "rootUri": None, "capabilities": {}}},
        {"jsonrpc": "2.0", "method": "initialized", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "shutdown", "params": None},
        {"jsonrpc": "2.0", "method": "exit", "params": None},
    ]
    finished = subprocess.run(
        [sys.executable, str(HERE / "lsp_server.py")],
        input=b"".join(frame(m) for m in messages),
        capture_output=True, timeout=60, cwd=HERE,
    )
    for part in finished.stdout.decode().split("Content-Length: ")[1:]:
        reply = json.loads(part.split("\r\n\r\n", 1)[1])
        if reply.get("id") == 1:
            provider = reply["result"]["capabilities"].get("executeCommandProvider") or {}
            return set(provider.get("commands", []))
    raise AssertionError("the server never answered initialize")


# --- the failure that takes activation down ----------------------------------


def test_no_extension_command_collides_with_a_server_command():
    """The client registers the server's commands under their own ids, so a
    shared id is registered twice. VS Code throws on the second, and everything
    after it in activate() never runs."""
    clash = registered() & server_commands()
    assert not clash, (
        f"{sorted(clash)} are registered by both the extension and the language "
        "client; rename the extension's, since the server's are its API"
    )


def test_the_extension_still_calls_the_server_commands():
    """Renaming the wrappers must not have renamed what they invoke."""
    called = set(re.findall(r"commands\.executeCommand\(\s*name", source()))
    invoked = set(re.findall(r"run\(\s*'([^']+)'", source()))
    assert invoked <= server_commands(), sorted(invoked - server_commands())
    assert invoked == server_commands(), sorted(server_commands() - invoked)


# --- the manifest agreeing with itself ---------------------------------------


def test_every_declared_command_is_registered():
    """A declared command that nothing registers appears in the palette and
    fails when chosen."""
    assert declared() - registered() == set()


def test_every_registered_command_is_declared():
    """An undeclared one works from a keybinding but cannot be found."""
    assert registered() - declared() == set()


def test_every_keybinding_names_a_declared_command():
    bound = {entry["command"] for entry in manifest()["contributes"]["keybindings"]}
    assert bound - declared() == set()


def test_every_keybinding_is_scoped_to_the_language():
    """tab and ctrl+b belong to the whole editor otherwise, which is a way to
    break VS Code for every other file the user has open."""
    for entry in manifest()["contributes"]["keybindings"]:
        assert "editorLangId == markright" in entry["when"], entry["command"]


def test_tab_yields_to_the_suggest_widget():
    """Completion is the input method here, so a tab that outdented instead of
    accepting a completion would be worse than no tab binding at all."""
    tab = [e for e in manifest()["contributes"]["keybindings"] if e["key"] == "tab"]
    assert tab
    for entry in tab:
        assert "!suggestWidgetVisible" in entry["when"]


# --- what the extension needs to exist at all --------------------------------


def test_it_activates_on_the_language_it_contributes():
    package = manifest()
    [language] = package["contributes"]["languages"]
    assert language["id"] == "markright"
    assert f"onLanguage:{language['id']}" in package["activationEvents"]


def test_the_file_extensions_are_the_ones_agreed():
    [language] = manifest()["contributes"]["languages"]
    assert set(language["extensions"]) == {".mr", ".markright"}


def test_unicode_highlighting_is_off_for_markright():
    """VS Code would otherwise flag every rail glyph and every EM space in the
    document as a suspicious character."""
    defaults = manifest()["contributes"]["configurationDefaults"]["[markright]"]
    assert defaults["editor.unicodeHighlight.ambiguousCharacters"] is False
    assert defaults["editor.unicodeHighlight.invisibleCharacters"] is False


def test_the_shim_holds_no_glyphs_of_its_own():
    """The whole point of it being a shim. Any MarkRight glyph appearing in the
    TypeScript is a second place the language is defined."""
    from markright import INLINE_PAIRS, KIND_OF_MARKER, META_FORMS, RAIL_CONTENT, RAIL_OTHER
    glyphs = {RAIL_CONTENT, RAIL_OTHER} | set(KIND_OF_MARKER) | set(META_FORMS)
    glyphs |= {g for _, o, c in INLINE_PAIRS for g in (o, c)}
    leaked = sorted(g for g in glyphs if g in source())
    assert not leaked, f"{leaked} appear in extension.ts; they belong in the server"
