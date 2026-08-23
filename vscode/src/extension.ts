/**
 * The VS Code shim for MarkRight.
 *
 * Deliberately thin. Everything about what MarkRight *means* — which glyph is a
 * delimiter, where a line may be folded, what a wrong separator should become —
 * lives in the Python language server, so every editor gets the same answers and
 * a fix reaches all of them at once. What is left here is only what LSP cannot
 * express: which keys are bound, and how the client wraps a line on screen.
 *
 * So the commands below carry no knowledge of the language. Each one sends a
 * position or a selection to the server and lets it decide what the edit is; the
 * server pushes the change back through workspace/applyEdit, which also lands it
 * in the undo history as a single step.
 */
import * as path from 'path';
import { ExtensionContext, Range, Selection, commands, window, workspace } from 'vscode';
import { LanguageClient, LanguageClientOptions, ServerOptions, TransportKind } from 'vscode-languageclient/node';

let client: LanguageClient;

/** Run a server command over the current selection or cursor. */
async function run(name: string, build: (selection: Selection, uri: string) => unknown[]) {
    const editor = window.activeTextEditor;
    if (!editor || editor.document.languageId !== 'markright') { return; }
    await commands.executeCommand(name, ...build(editor.selection, editor.document.uri.toString()));
}

/**
 * Positions cross the boundary as one-based line and column, which is how the
 * parser counts and what the server's Edit dataclass speaks. VS Code counts
 * columns in UTF-16 units and Python in code points, so the column is measured
 * against the line's text rather than passed through.
 */
function column(line: string, character: number): number {
    return [...line.slice(0, character)].length + 1;
}

export function activate(context: ExtensionContext) {
    const settings = workspace.getConfiguration('markright');
    const configured = settings.get<string>('server.path') || '';
    const server = configured || path.join(context.extensionPath, '..', 'lsp_server.py');

    const options: ServerOptions = {
        command: settings.get<string>('server.python') || 'python3',
        args: [server],
        transport: TransportKind.stdio,
    };
    const clientOptions: LanguageClientOptions = {
        documentSelector: [{ scheme: 'file', language: 'markright' }],
    };
    client = new LanguageClient('markright', 'MarkRight', options, clientOptions);
    client.start();

    const line = (selection: Selection) =>
        window.activeTextEditor!.document.lineAt(selection.start.line).text;

    const surround = (kind: string) => () => run('markright.surround', (selection, uri) => {
        const text = line(selection);
        // An empty selection surrounds the word the cursor is in, which is what
        // pressing Ctrl-B mid-word means everywhere else.
        const range = selection.isEmpty
            ? window.activeTextEditor!.document.getWordRangeAtPosition(selection.start) ?? new Range(selection.start, selection.start)
            : selection;
        return [uri, range.start.line + 1, column(text, range.start.character), column(text, range.end.character), kind];
    });

    const reindent = (by: number) => () => run('markright.reindent', (selection, uri) =>
        [uri, selection.start.line + 1, selection.end.line + 1, by]);

    context.subscriptions.push(
        commands.registerCommand('markright.bold', surround('bold')),
        commands.registerCommand('markright.italic', surround('italic')),
        commands.registerCommand('markright.underline', surround('underline')),
        commands.registerCommand('markright.highlight', surround('highlight')),
        commands.registerCommand('markright.indent', reindent(1)),
        commands.registerCommand('markright.outdent', reindent(-1)),
        commands.registerCommand('markright.rewrap', () =>
            run('markright.rewrap', (_selection, uri) =>
                [uri, settings.get<number>('wrapColumn') ?? 80])),
        commands.registerCommand('markright.addReference', () =>
            run('markright.addReference', (selection, uri) => {
                const text = line(selection);
                return [uri, selection.start.line + 1,
                        column(text, selection.start.character),
                        column(text, selection.end.character)];
            })),
        commands.registerCommand('markright.addCodeBlock', () =>
            run('markright.addCodeBlock', (selection, uri) =>
                [uri, selection.start.line + 1])),
    );
}

export function deactivate(): Thenable<void> | undefined {
    return client?.stop();
}
