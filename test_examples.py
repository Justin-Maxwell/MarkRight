"""The worked examples, as tests.

These were only ever run by roundtrip.py, which is a script nobody runs in CI.
That gap let a crash on link spans through — the property generator makes no
links, and no other test carried one.
"""

import pytest

from examples import CASES, build
from from_markdown import transpile as md_to_mr
from to_markdown import transpile as mr_to_md


@pytest.mark.parametrize("name", [n for n, _ in CASES])
def test_worked_example_roundtrips(name):
    lines = dict(CASES)[name]
    source = build(lines)
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


def test_link_with_its_expansion_survives():
    source = build([
        (1, "node", "See ⸉the upgrade guide⸈¹⸊ before deploying."),
        (2, "metanode", "⸈¹ https://example.com/upgrade"),
    ])
    markdown, warnings = mr_to_md(source)
    assert "[the upgrade guide](https://example.com/upgrade)" in markdown
    assert not warnings
    assert md_to_mr(markdown) == source


def test_link_inside_emphasis():
    source = build([
        (1, "node", "⸢See ⸉the guide⸈¹⸊ now⸣"),
        (2, "metanode", "⸈¹ https://example.com/guide"),
    ])
    markdown, _ = mr_to_md(source)
    assert md_to_mr(markdown) == source


def test_link_missing_its_expansion_warns():
    """Error tolerance: a dangling ref renders with an empty target and says so
    rather than failing the transpile."""
    source = build([(1, "node", "See ⸉the guide⸈¹⸊.")])
    _, warnings = mr_to_md(source)
    assert any("no expansion" in w for w in warnings)
