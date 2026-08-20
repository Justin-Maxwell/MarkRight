"""Command line for MarkRight.

Three things a document wants doing to it, none of which could be done from a
shell before this: convert it, lint it, and check that it survives the round
trip.

Direction is detected from content, not from a file extension — no extension
for MarkRight is settled, and content is the stronger signal anyway. A
MarkRight document carries a rail glyph at the start of every line, so the test
is a majority rather than a sighting: this project's own README quotes MarkRight
inside a fenced block and must not be mistaken for one.

Streams follow the usual convention. A converted document goes to stdout, so
`cli.py convert a.mr > a.md` writes a clean file; the warnings about what it
lost go to stderr, so they survive the redirect. A command whose whole job is
to report — lint, check — writes its report to stdout, because there the report
is the output.
"""

import argparse
import difflib
import sys
from pathlib import Path

from from_markdown import parse_markdown
from lint import lint
from markright import RAIL_CONTENT, RAIL_OTHER, SOH, Header, emit
from to_markdown import Options
from to_markdown import transpile as mr_to_md

MARKRIGHT, MARKDOWN = "markright", "markdown"
OTHER = {MARKRIGHT: MARKDOWN, MARKDOWN: MARKRIGHT}

LANGUAGES = {
    "markright": MARKRIGHT, "mr": MARKRIGHT,
    "markdown": MARKDOWN, "md": MARKDOWN, "gfm": MARKDOWN,
}

RANK = {"info": 0, "warn": 1, "error": 2}

OK, FAILED, UNUSABLE = 0, 1, 2


# --- detection ---------------------------------------------------------------


def detect(source: str) -> str:
    """Which language a document is written in, from its content alone.

    The version header settles it outright. Failing that, every line of a
    MarkRight document opens with a rail glyph, so a majority of lines doing so
    is the test.

    Fenced blocks are skipped first, because that is where a Markdown document
    quotes MarkRight — this project's README does exactly that, and a sample
    long enough to outweigh the prose around it would otherwise carry the vote.
    Skipping them costs nothing on the other side: a MarkRight line always
    opens with a rail, so a fence can never be one.
    """
    if source.startswith(SOH + "MarkRight"):
        return MARKRIGHT

    lines, fenced = [], False
    for line in source.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and line.strip():
            lines.append(line)

    railed = sum(line[0] in (RAIL_CONTENT, RAIL_OTHER) for line in lines)
    return MARKRIGHT if lines and railed * 2 >= len(lines) else MARKDOWN


def language(name: str) -> str:
    try:
        return LANGUAGES[name.lower()]
    except KeyError:
        raise argparse.ArgumentTypeError(
            f"unknown language {name!r}; expected one of "
            + ", ".join(sorted(LANGUAGES))
        ) from None


# --- conversion --------------------------------------------------------------


def to_markright(source: str, dialect: str) -> tuple[str, list[str]]:
    """Markdown in, MarkRight out.

    from_markdown.transpile drops the warnings on the floor, and a block it
    could find no MarkRight form for is exactly what a caller needs told.
    """
    doc = parse_markdown(source, dialect)
    return emit(doc), doc.warnings


def convert(source: str, target: str, options: Options,
            dialect: str) -> tuple[str, list[str]]:
    """A document to the named language, whichever one it started as.

    Asking for the language it already is means normalise: it goes across and
    comes back, which is what settles a hand-written document into canonical
    form. That is also how `check` does its work.
    """
    warnings: list[str] = []
    text, here = source, detect(source)
    while True:
        if here == MARKRIGHT:
            text, said = mr_to_md(text, options)
        else:
            text, said = to_markright(text, dialect)
        warnings += said
        here = OTHER[here]
        if here == target:
            return text, warnings


# --- input and output --------------------------------------------------------


def read(path: str | None) -> str:
    # The trailing newline belongs to the file, not to the document — neither
    # emitter writes one and write() puts it back. Dropping it here makes read
    # and write inverses, so `check` on an ordinary text file does not report
    # its final newline as a line that changed.
    source = sys.stdin.read() if path in (None, "-") else Path(path).read_text(
        encoding="utf-8"
    )
    return source.removesuffix("\n")


def write(path: str | None, text: str) -> None:
    # A file gets the trailing newline a POSIX text file is expected to end
    # with; neither emitter writes one. print supplies the same thing to stdout.
    if path in (None, "-"):
        print(text)
    else:
        Path(path).write_text(text + "\n", encoding="utf-8")


def named(path: str | None) -> str:
    return "<stdin>" if path in (None, "-") else path


def show_diff(before: str, after: str, from_label: str, to_label: str) -> None:
    for line in difflib.unified_diff(
        before.split("\n"), after.split("\n"), from_label, to_label,
        lineterm="", n=1,
    ):
        print(line)


def options_from(args: argparse.Namespace) -> Options:
    return Options(
        dedicated_marks=args.dedicated_marks,
        descriptions_as_comments=args.descriptions_as_comments,
    )


# --- commands ----------------------------------------------------------------


def command_convert(args: argparse.Namespace) -> int:
    source = read(args.file)
    target = args.to or OTHER[detect(source)]
    text, warnings = convert(source, target, options_from(args), args.dialect)

    write(args.output, text)
    if not args.quiet:
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
    return FAILED if warnings and args.strict else OK


def command_lint(args: argparse.Namespace) -> int:
    floor = RANK[args.severity]
    paths = args.files or [None]
    labelled = len(paths) > 1
    shown, worst = 0, "info"

    for path in paths:
        for finding in lint(read(path), markdown_hazards=args.markdown_hazards):
            if RANK[finding.severity] < floor:
                continue
            shown += 1
            if RANK[finding.severity] > RANK[worst]:
                worst = finding.severity
            print(f"{named(path)}:{finding}" if labelled else str(finding))

    print(f"\n{shown} finding(s)")
    if not shown:
        return OK
    return FAILED if args.strict or worst == "error" else OK


def command_check(args: argparse.Namespace) -> int:
    """The round trip, on a real document.

    What holds is idempotence, not byte identity: a first pass may canonicalise
    — reordering spans of identical extent, restoring a keyword the shape
    implies — and every pass after it must change nothing. So this runs two,
    and only the second one failing is a defect.
    """
    source = read(args.file)
    label, home = named(args.file), detect(source)
    options = options_from(args)

    once, warnings = convert(source, home, options, args.dialect)
    twice, _ = convert(once, home, options, args.dialect)

    print(f"{label}: read as {home}")
    for warning in warnings:
        print(f"  warning: {warning}")

    if once == source:
        print("  canonical — the round trip is byte-identical")
    else:
        changed = sum(
            1 for line in difflib.ndiff(source.split("\n"), once.split("\n"))
            if line[0] in "+-"
        )
        print(f"  canonicalised — {changed} line(s) differ after one pass")
        if not args.quiet:
            show_diff(source, once, f"{label}", f"{label} (1 pass)")

    if twice != once:
        print("  NOT IDEMPOTENT — a second pass changed it again")
        show_diff(once, twice, f"{label} (1 pass)", f"{label} (2 passes)")
        return FAILED

    print("  stable — a second pass changes nothing")
    return OK


# --- argument parsing --------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Convert, lint and round-trip MarkRight documents.",
    )
    parser.add_argument(
        "--version", action="version",
        version=f"MarkRight {Header().version}",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def transpiler_flags(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--dedicated-marks", action="store_true",
            help="write underline and highlight as <u> and <mark> rather than "
                 "as the underscore emphasis spellings; only affects Markdown output",
        )
        sub.add_argument(
            "--descriptions-as-comments", action="store_true",
            help="send a description to an HTML comment instead of a visible "
                 "paragraph; only affects Markdown output",
        )
        sub.add_argument(
            "--dialect", default="boxdraw",
            help="dialect recorded in the MarkRight version header (default: boxdraw)",
        )

    convert_command = commands.add_parser(
        "convert",
        help="transpile a document to the other language",
        description="Transpile a document. The language it is written in is "
                    "detected from its content, and the default target is the "
                    "other one. Naming the language it already is means "
                    "normalise: it goes across and comes back.",
    )
    convert_command.add_argument("file", nargs="?", help="input file, or - for stdin")
    convert_command.add_argument("-o", "--output", help="output file (default: stdout)")
    convert_command.add_argument(
        "--to", type=language, metavar="LANG",
        help="target language: markright/mr or markdown/md",
    )
    convert_command.add_argument("-q", "--quiet", action="store_true",
                                 help="suppress warnings")
    convert_command.add_argument("--strict", action="store_true",
                                 help="exit non-zero if anything was warned about")
    transpiler_flags(convert_command)
    convert_command.set_defaults(run=command_convert)

    lint_command = commands.add_parser(
        "lint",
        help="report on a MarkRight document",
        description="Report on a MarkRight document. The linter never rejects "
                    "one — any sequence of characters parses — so the exit code "
                    "is a signal to the shell, not a verdict on the document.",
    )
    lint_command.add_argument("files", nargs="*", help="input files, or - for stdin")
    lint_command.add_argument(
        "--severity", choices=sorted(RANK, key=RANK.get), default="info",
        help="lowest severity to report (default: info)",
    )
    lint_command.add_argument(
        "--strict", action="store_true",
        help="exit non-zero on any reported finding, not only on an error",
    )
    lint_command.add_argument(
        "--markdown-hazards", action="store_true",
        help="also report text Markdown would read as markup, which the writer "
             "escapes. Nothing here is broken; it is for a document meant to "
             "survive hand-editing on the Markdown side",
    )
    lint_command.set_defaults(run=command_lint)

    check_command = commands.add_parser(
        "check",
        help="round-trip a document and report what changed",
        description="Convert a document to the other language and back, twice. "
                    "A first pass may canonicalise; every pass after it must "
                    "change nothing, and only that failing is a defect.",
    )
    check_command.add_argument("file", nargs="?", help="input file, or - for stdin")
    check_command.add_argument("-q", "--quiet", action="store_true",
                               help="report the count of changed lines without the diff")
    transpiler_flags(check_command)
    check_command.set_defaults(run=command_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except OSError as error:
        print(f"cli.py: {error}", file=sys.stderr)
        return UNUSABLE


if __name__ == "__main__":
    # Every glyph in the line grammar is outside ASCII, so a machine whose
    # locale is not UTF-8 would fail on the first rail rather than on anything
    # to do with the document.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
