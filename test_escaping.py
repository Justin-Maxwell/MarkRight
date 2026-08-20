"""The two escapes, which are different mechanisms pointing opposite ways.

␛ is MarkRight's, and it protects MarkRight's own brackets. Its runs count
**linearly**: a run of N leaves N-1 as data and protects the character after
it, so ␛␛␛␛* reads as ␛␛␛* — not ␛␛* as pairwise counting would give. Writing
N literal escapes therefore takes N+1 rather than doubling.

The backslash is Markdown's, and it protects text that Markdown would read as
markup. MarkRight spells its formatting with brackets, so * _ ` [ are ordinary
content in a MarkRight document — content Markdown will happily turn into
emphasis or a bullet.

They meet at the passthrough rule: a character that arrived through ␛ is
exempt from the Markdown protection and goes out bare. That is the author
saying "emit real Markdown syntax", and it is the only way to do so.
"""

import pytest

from examples import build
from from_markdown import as_content
from from_markdown import transpile as md_to_mr
from hazards import positions
from lint import lint
from markright import parse_inline
from to_markdown import transpile as mr_to_md


def node(text: str) -> str:
    return build([(1, "node", text)])


def roundtrip(text: str) -> tuple[str, str]:
    source = node(text)
    markdown, _ = mr_to_md(source)
    return markdown.split("\n")[0], md_to_mr(markdown)


# --- ␛, counted linearly -----------------------------------------------------

RUNS = [
    ("␛*", "*"),
    ("␛␛*", "␛*"),
    ("␛␛␛*", "␛␛*"),
    ("␛␛␛␛*", "␛␛␛*"),
    ("␛␛␛␛␛*", "␛␛␛␛*"),
]


@pytest.mark.parametrize("raw,plain", RUNS, ids=[r for r, _ in RUNS])
def test_a_run_of_escapes_loses_exactly_one(raw, plain):
    """One strip per run, never one per pair — pairwise counting would make
    ␛␛␛␛* into ␛␛*, which is not the rule."""
    assert parse_inline(raw).plain == plain


@pytest.mark.parametrize("raw,plain", RUNS, ids=[r for r, _ in RUNS])
def test_every_character_of_a_run_is_marked_escaped(raw, plain):
    """All of them are data rather than markup, so none may be read as a
    delimiter and none may be protected with a backslash on the way out."""
    assert parse_inline(raw).escaped == frozenset(range(len(plain)))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_markright_source_carries_one_more_escape_than_its_text(count):
    """Reading strips one per run, so writing has to add one back."""
    assert as_content("␛" * count + "x") == "␛" * (count + 1) + "x"


@pytest.mark.parametrize("depth", [1, 2, 3])
def test_a_round_trip_spends_one_level_of_escape_depth(depth):
    """The count is how many parsers a character still has to survive as
    ordinary text, not a quantity of data — so a document that has been
    through one has one fewer, and ␛ is the only character this is true of."""
    markdown = f"A {'␛' * depth} literal."
    once, _ = mr_to_md(md_to_mr(markdown))
    assert once == f"A {'␛' * (depth - 1)} literal."


def test_escape_depth_bottoms_out_rather_than_oscillating():
    markdown = "A ␛␛␛ literal."
    for _ in range(3):
        markdown, _ = mr_to_md(md_to_mr(markdown))
    assert "␛" not in markdown
    again, _ = mr_to_md(md_to_mr(markdown))
    assert again == markdown


def test_a_bare_escape_in_source_is_an_escape_and_not_data():
    """Which is the whole rule stated the other way round: to put one escape
    character in a document you write two."""
    assert parse_inline("a ␛ b").plain == "a  b"     # the ␛ goes, the space it
    assert parse_inline("a ␛␛ b").plain == "a ␛ b"   # protected stays


# --- ␛ binds in the Markdown parser too --------------------------------------
#
# It is the transpiler's escape, not MarkRight's, so it binds in every parser
# the transpiler runs — and with no exception for code spans or fences. An
# exception is exactly what makes CommonMark's own backslash hard to reason
# about, where `\` inside a code span is a literal backslash because code
# spans bind tighter.

BINDS = [
    ("a closing backtick", "A `x␛` here.", "A `x` here."),
    ("an opening backtick", "A ␛`x` here.", "A `x` here."),
    ("a star", "A ␛*x* here.", "A *x* here."),
    ("a bullet", "␛* not a bullet", "* not a bullet"),
    ("a star inside a code span", "A `x␛*y` here.", "A ⸦x*y⸧ here."),
]


@pytest.mark.parametrize("markdown,expected", [(m, e) for _, m, e in BINDS],
                         ids=[n for n, _, _ in BINDS])
def test_the_escape_binds_before_markdown_is_parsed(markdown, expected):
    assert md_to_mr(markdown).split("\n")[1][4:] == expected


def test_it_binds_inside_a_fenced_block_as_well():
    """No exception anywhere. ␛ is essentially never in real content — U+241B
    is a symbol *for* escape — so the cost of the rule holding everywhere is
    far smaller than the cost of remembering where it does not."""
    source = md_to_mr("```\na␛*b\n```\n")
    assert "a*b" in source
    assert "␛" not in source


def test_an_escaped_delimiter_is_written_back_the_markdown_way():
    """␛ and the backslash both say "literal", so the trip out picks one
    canonical spelling rather than carrying both."""
    back, _ = mr_to_md(md_to_mr("A ␛*x* here."))
    assert back == r"A \*x\* here."


def test_a_run_protects_the_character_after_it():
    assert parse_inline("␛␛⸢bold⸣").plain == "␛⸢bold⸣"
    assert not parse_inline("␛␛⸢bold⸣").spans        # the ⸢ never opened


# --- the passthrough ---------------------------------------------------------


def test_an_escaped_character_reaches_markdown_bare():
    """␛ is the author's way to emit real Markdown syntax. Nothing else can."""
    markdown, _ = roundtrip("*this␛*")
    assert markdown == "*this*"


def test_and_therefore_comes_back_as_italic():
    """Documented, not a defect: the author asked for real asterisks, Markdown
    read them as emphasis, and reading that back says emphasis."""
    _, back = roundtrip("*this␛*")
    assert back == node("⹙this⹚")


def test_an_escaped_character_is_exempt_from_the_hazard_test():
    """Which is what makes the above work — with the escaped asterisk hidden,
    the bare one is a lone run, and a lone run cannot emphasise."""
    plain = parse_inline("*this␛*")
    assert positions(plain.plain, plain.escaped) == set()


def test_the_second_pass_is_then_stable():
    _, once = roundtrip("*this␛*")
    markdown, _ = mr_to_md(once)
    assert md_to_mr(markdown) == once


# --- the backslash -----------------------------------------------------------
#
# A footnote asterisk hugs the end of a word, so it is right-flanking only: it
# can close, and nothing opens. Two of them still cannot emphasise. That is why
# the whole family passes through untouched.

SAFE = [
    ("trailing footnote", "Terms apply*"),
    ("leading footnote", "*Terms apply"),
    ("two footnotes", "Free* shipping* applies"),
    ("footnote in a sentence", "A footnote marker* and another*"),
    ("a pointer type", "Both char* and void* work."),
    ("globs", "Match *.py and *.md files"),
    ("spaced multiplication", "2 * 3 = 6"),
    ("snake case", "snake_case_name and other_name"),
    ("a filename", "file_name.txt here"),
    ("a bracket pair", "A [bracketed] aside."),
    ("an array index", "An array a[0] index."),
    ("a comparison", "5 > 3 and 2 < 4"),
    ("a hashtag", "The #hashtag convention"),
    ("a numbered sentence", "See section 1. It explains why."),
]

PROTECTED = [
    ("intraword stars", "2*3 and 4*5"),
    ("exponents", "x**2 and y**3"),
    ("literal bold", "Write **bold** with two stars"),
    ("dunder", "The __init__ method"),
    ("literal italic", "The _emphasis_ here"),
    ("backticks", "Use `code` here"),
    ("a bullet", "* not a bullet, just a star"),
    ("a quote", "> not a quote, a comparison"),
    ("a heading", "# not a heading"),
    ("an ordered list", "1. not a list"),
    ("a thematic break", "***"),
    ("a link shape", "Not [a link](really) here."),
]


@pytest.mark.parametrize("text", [t for _, t in SAFE], ids=[n for n, _ in SAFE])
def test_safe_text_is_left_alone(text):
    markdown, back = roundtrip(text)
    assert "\\" not in markdown
    assert back == node(text)


@pytest.mark.parametrize("text", [t for _, t in PROTECTED],
                         ids=[n for n, _ in PROTECTED])
def test_hazardous_text_is_protected_and_survives(text):
    markdown, back = roundtrip(text)
    assert "\\" in markdown
    assert back == node(text)


def test_a_literal_star_coexists_with_real_italic():
    """The writer's own delimiters are markup and the content's are not, and
    both appear on one line without either being disturbed."""
    markdown, back = roundtrip("A ⹙real italic⹚ and a literal * star")
    assert markdown == "A *real italic* and a literal * star"
    assert back == node("A ⹙real italic⹚ and a literal * star")


def test_nothing_is_escaped_inside_a_code_span():
    """A backslash is literal inside a code span, so protecting there would put
    one into the code. Nothing needs it: the content is verbatim to Markdown."""
    markdown, back = roundtrip("Run ⸦a * b⸧ twice")
    assert "\\" not in markdown
    assert back == node("Run ⸦a * b⸧ twice")


def test_a_table_cell_gets_no_block_protection():
    """A cell never begins a line of its own, so the block rules cannot apply
    and a leading * in one is not a bullet."""
    source = build([
        (1, "node", "Numbers"),
        (2, "metanode", "⸋ $table"),
        (2, "node", "Metric"),
        (3, "node", "Value"),
        (2, "node", "* a starred label"),
        (3, "node", "12"),
    ])
    markdown, _ = mr_to_md(source)
    assert "\\*" not in markdown
    assert md_to_mr(markdown) == source


def test_the_backslash_never_reaches_the_markright_side():
    for _, text in PROTECTED:
        assert "\\" not in md_to_mr(mr_to_md(node(text))[0])


# --- the linter --------------------------------------------------------------


HAZARD_DOCUMENT = build([
    (1, "node", "Notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "Terms apply* — safe, and not reported."),
    (2, "node", "The __init__ method is not."),
])


def test_the_hazard_rule_is_off_by_default():
    assert not [f for f in lint(HAZARD_DOCUMENT) if f.code == "MR021"]


def test_the_hazard_rule_reports_when_asked():
    found = [f for f in lint(HAZARD_DOCUMENT, markdown_hazards=True)
             if f.code == "MR021"]
    assert len(found) == 1
    assert found[0].severity == "info"


def test_it_stays_quiet_on_a_footnote_asterisk():
    source = build([(1, "node", "Terms apply* and more*")])
    assert not [f for f in lint(source, markdown_hazards=True) if f.code == "MR021"]


def test_it_stays_quiet_inside_a_code_block():
    """Fenced content is verbatim on both sides, so it is never escaped and
    reporting it would be noise."""
    source = build([
        (1, "node", "def f(*args):"),
        (2, "metanode", "⸋ $blockcode=python"),
    ])
    assert not [f for f in lint(source, markdown_hazards=True) if f.code == "MR021"]


def test_indented_text_is_reported_because_no_escape_fixes_it():
    """Four leading spaces make an indented code block, and only changing the
    indentation prevents that."""
    source = build([(1, "node", "    indented four spaces")])
    found = [f for f in lint(source, markdown_hazards=True) if f.code == "MR022"]
    assert len(found) == 1
    assert found[0].severity == "warn"


def test_the_writer_warns_about_indentation_too():
    _, warnings = mr_to_md(node("    indented four spaces"))
    assert any("indented code block" in w for w in warnings)
