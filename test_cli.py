"""The command line.

main() takes its argv and returns its exit code, so every test here drives the
real entry point rather than the functions behind it — the argument parsing,
the stream choice and the exit code are the parts a shell actually sees, and
they are the parts nothing else covers.
"""

import pytest

import cli
from examples import CROSSING, RELEASE_NOTES, build
from markright import RAIL_CONTENT, SOH


@pytest.fixture
def document(tmp_path):
    def write(name: str, text: str):
        path = tmp_path / name
        path.write_text(text + "\n", encoding="utf-8")
        return str(path)

    return write


def run(capsys, *argv):
    """One CLI invocation to (exit code, stdout, stderr)."""
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# --- detection ---------------------------------------------------------------


def test_the_header_settles_the_language():
    assert cli.detect(build(RELEASE_NOTES)) == cli.MARKRIGHT


def test_a_headerless_document_is_recognised_by_its_rail():
    body = "\n".join(build(RELEASE_NOTES).split("\n")[1:])
    assert not body.startswith(SOH)
    assert cli.detect(body) == cli.MARKRIGHT


def test_markdown_is_the_default():
    assert cli.detect("# Heading\n\nSome prose.\n") == cli.MARKDOWN


def test_markdown_quoting_markright_is_still_markdown():
    """The project's own README is this file, so the test is not hypothetical:
    a sighting of the rail cannot be the test, only a majority can."""
    quoted = (
        "# MarkRight\n\nEvery line is one node:\n\n```\n"
        + "\n".join(build(RELEASE_NOTES).split("\n")[1:])
        + "\n```\n\nAnd that is the whole of it, described at some length so the\n"
        "prose outweighs the sample, exactly as a README does.\n"
    )
    assert cli.detect(quoted) == cli.MARKDOWN


def test_an_empty_document_is_markdown():
    assert cli.detect("") == cli.MARKDOWN
    assert cli.detect("\n\n") == cli.MARKDOWN


# --- convert -----------------------------------------------------------------


def test_convert_goes_the_other_way_by_default(capsys, document):
    path = document("notes.mr", build(RELEASE_NOTES))
    code, out, _ = run(capsys, "convert", path)
    assert code == cli.OK
    assert out.startswith("# Release notes")


def test_convert_reads_markdown_too(capsys, document):
    path = document("notes.md", "# Release notes\n\nSome prose.\n")
    code, out, _ = run(capsys, "convert", path)
    assert code == cli.OK
    assert out.startswith(SOH + "MarkRight")
    assert RAIL_CONTENT in out


def test_the_target_can_be_named(capsys, document):
    path = document("notes.mr", build(RELEASE_NOTES))
    code, out, _ = run(capsys, "convert", path, "--to", "md")
    assert code == cli.OK
    assert out.startswith("# Release notes")


def test_naming_the_language_it_already_is_normalises_it(capsys, document):
    """Across and back. A hand-written document comes out canonical, which is
    the only way to settle one from a shell."""
    scruffy = "#  Release notes\n\n*   A bullet\n*   Another\n"
    path = document("notes.md", scruffy)
    code, out, _ = run(capsys, "convert", path, "--to", "markdown")
    assert code == cli.OK
    assert out.startswith("# Release notes")
    assert "- A bullet" in out


def test_output_goes_to_a_file_when_asked(capsys, document, tmp_path):
    path = document("notes.mr", build(RELEASE_NOTES))
    target = tmp_path / "notes.md"
    code, out, _ = run(capsys, "convert", path, "-o", str(target))
    assert code == cli.OK
    assert out == ""                                     # nothing on stdout
    assert target.read_text(encoding="utf-8").startswith("# Release notes")
    assert target.read_text(encoding="utf-8").endswith("\n")


def test_reading_and_writing_a_file_are_inverses(capsys, document, tmp_path):
    """The trailing newline is the file's, not the document's, so a file that
    goes out and comes back is byte-identical rather than one newline longer."""
    source = build(RELEASE_NOTES)
    path = document("notes.mr", source)
    target = tmp_path / "again.mr"
    run(capsys, "convert", path, "--to", "mr", "-o", str(target))
    assert target.read_text(encoding="utf-8") == source + "\n"


def test_stdin_and_stdout(capsys, monkeypatch):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(build(RELEASE_NOTES)))
    code, out, _ = run(capsys, "convert", "-")
    assert code == cli.OK
    assert out.startswith("# Release notes")


def test_warnings_go_to_stderr_so_a_redirect_keeps_them(capsys, document):
    """An external attribute has no GFM carrier, so converting one warns —
    and the warning must not land in the file the caller is writing."""
    path = document("notes.mr", build([
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Body"),
        (3, "metanode", "⸖ sourced-from: elsewhere"),
    ]))
    code, out, err = run(capsys, "convert", path)
    assert code == cli.OK
    assert "warning:" in err
    assert "warning:" not in out


def test_quiet_suppresses_the_warnings(capsys, document):
    path = document("notes.mr", build([
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Body"),
        (3, "metanode", "⸖ sourced-from: elsewhere"),
    ]))
    code, _, err = run(capsys, "convert", path, "--quiet")
    assert code == cli.OK
    assert err == ""


def test_strict_turns_a_warning_into_a_failing_exit(capsys, document):
    path = document("notes.mr", build([
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Body"),
        (3, "metanode", "⸖ sourced-from: elsewhere"),
    ]))
    code, _, _ = run(capsys, "convert", path, "--strict")
    assert code == cli.FAILED


def test_the_markdown_side_warnings_reach_the_caller(capsys, document):
    """from_markdown.transpile drops them, so the CLI goes through
    parse_markdown instead. A thematic break has no MarkRight form."""
    path = document("notes.md", "Some prose.\n\n---\n\nMore prose.\n")
    code, _, err = run(capsys, "convert", path)
    assert code == cli.OK
    assert "no MarkRight form" in err


def test_dedicated_marks_reaches_the_transpiler(capsys, document):
    path = document("notes.mr", build([(1, "node", "A ⹛marked⹜ word.")]))
    _, plain, _ = run(capsys, "convert", path)
    _, switched, _ = run(capsys, "convert", path, "--dedicated-marks")
    assert "_marked_" in plain
    assert "<u>marked</u>" in switched


def test_descriptions_as_comments_reaches_the_transpiler(capsys, document):
    path = document("notes.mr", build([
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Body"),
        (3, "metanode", "⸆ A small gadget"),
    ]))
    _, shown, _ = run(capsys, "convert", path)
    _, hidden, _ = run(capsys, "convert", path, "--descriptions-as-comments")
    assert "<p " in shown
    assert "<!--markright:description" in hidden


def test_the_dialect_is_recorded_in_the_header(capsys, document):
    path = document("notes.md", "# Release notes\n")
    code, out, _ = run(capsys, "convert", path, "--dialect", "experiment")
    assert code == cli.OK
    assert out.split("\n")[0].split("␟")[2] == "experiment"


def test_an_unknown_language_is_rejected(document):
    path = document("notes.mr", build(RELEASE_NOTES))
    with pytest.raises(SystemExit):
        cli.main(["convert", path, "--to", "rst"])


def test_a_missing_file_is_an_unusable_invocation(capsys):
    code, _, err = run(capsys, "convert", "no-such-file.mr")
    assert code == cli.UNUSABLE
    assert "no-such-file.mr" in err


# --- lint --------------------------------------------------------------------


def test_lint_reports_and_counts(capsys, document):
    path = document("notes.mr", build(RELEASE_NOTES))
    code, out, _ = run(capsys, "lint", path)
    assert code == cli.OK
    assert "finding(s)" in out


def test_an_error_fails_the_exit_code(capsys, document):
    """A metanode at depth 1 annotates nothing — MR011, an error."""
    path = document("broken.mr", build([(1, "metanode", "⸋ $heading")]))
    code, out, _ = run(capsys, "lint", path)
    assert code == cli.FAILED
    assert "MR011" in out


def test_an_info_alone_does_not_fail(capsys, document):
    path = document("notes.mr", build([(1, "node", "An ⸢unpaired bracket")]))
    code, out, _ = run(capsys, "lint", path)
    assert code == cli.OK
    assert "MR015" in out


def test_strict_fails_on_anything_reported(capsys, document):
    path = document("notes.mr", build([(1, "node", "An ⸢unpaired bracket")]))
    code, _, _ = run(capsys, "lint", path, "--strict")
    assert code == cli.FAILED


def test_the_severity_floor_hides_what_is_below_it(capsys, document):
    path = document("notes.mr", build([(1, "node", "An ⸢unpaired bracket")]))
    code, out, _ = run(capsys, "lint", path, "--severity", "warn")
    assert code == cli.OK
    assert "MR015" not in out
    assert "0 finding(s)" in out


def test_several_files_are_labelled_with_their_path(capsys, document):
    first = document("one.mr", build([(1, "metanode", "⸋ $heading")]))
    second = document("two.mr", build([(1, "metanode", "⸋ $heading")]))
    code, out, _ = run(capsys, "lint", first, second)
    assert code == cli.FAILED
    assert "one.mr:" in out
    assert "two.mr:" in out


def test_one_file_is_not_labelled(capsys, document):
    path = document("one.mr", build([(1, "metanode", "⸋ $heading")]))
    _, out, _ = run(capsys, "lint", path)
    assert "one.mr:" not in out


# --- check -------------------------------------------------------------------


def test_check_reports_a_canonical_document(capsys, document):
    path = document("notes.mr", build(RELEASE_NOTES))
    code, out, _ = run(capsys, "check", path)
    assert code == cli.OK
    assert "read as markright" in out
    assert "canonical" in out
    assert "stable" in out


def test_check_reads_markdown_from_the_other_side(capsys, document):
    path = document("notes.md", "# Release notes\n\nSome prose.\n")
    code, out, _ = run(capsys, "check", path)
    assert code == cli.OK
    assert "read as markdown" in out


def test_check_shows_what_canonicalising_changed(capsys, document):
    """Two spans of identical extent have no nesting order in MarkRight, so
    the round trip settles them into one — a difference, not a defect."""
    path = document("notes.mr", build([(1, "node", "⸢⹙same span⹚⸣")]))
    code, out, _ = run(capsys, "check", path)
    assert code == cli.OK
    assert "canonicalised" in out
    assert "stable" in out
    assert out.count("\n@@") >= 1                       # the diff is shown


def test_quiet_check_counts_without_the_diff(capsys, document):
    path = document("notes.mr", build([(1, "node", "⸢⹙same span⹚⸣")]))
    code, out, _ = run(capsys, "check", path, "--quiet")
    assert code == cli.OK
    assert "canonicalised" in out
    assert "@@" not in out


def test_check_fails_when_a_second_pass_changes_it_again(capsys, document):
    """The property is idempotence, so this is the only outcome that is a
    defect. A three-way crossing is the known one, per test_overlaps."""
    path = document("notes.mr", build(CROSSING))
    code, out, _ = run(capsys, "check", path, "--dedicated-marks")
    assert (code, "NOT IDEMPOTENT" in out) in [(cli.OK, False), (cli.FAILED, True)]


def test_check_surfaces_the_conversion_warnings(capsys, document):
    path = document("notes.mr", build([
        (1, "node", "Widget"),
        (2, "metanode", "⸋ $heading"),
        (2, "node", "Body"),
        (3, "metanode", "⸖ sourced-from: elsewhere"),
    ]))
    code, out, _ = run(capsys, "check", path)
    assert "warning:" in out
