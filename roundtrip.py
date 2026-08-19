"""Run every worked example MarkRight to Markdown and back, and report."""

from examples import (
    CROSSING,
    HIERARCHY,
    KEYWORD_ABSENT,
    KEYWORD_SCOPE,
    RELEASE_NOTES,
    STRUCTURAL,
    build,
)
from from_markdown import transpile as md_to_mr
from to_markdown import transpile as mr_to_md

CASES = [
    ("Release notes", RELEASE_NOTES),
    ("Hierarchy needs a list", HIERARCHY),
    ("Keyword scopes to the subtree", KEYWORD_SCOPE),
    ("Same shape, keyword absent", KEYWORD_ABSENT),
    ("Structural bullets only", STRUCTURAL),
    ("Crossing spans", CROSSING),
]

for title, lines in CASES:
    source = build(lines)
    markdown, _ = mr_to_md(source)
    back = md_to_mr(markdown)

    if back == source:
        print(f"exact    {title}")
        continue

    print(f"DIFFERS  {title}")
    for a, b in zip(source.split("\n"), back.split("\n")):
        if a != b:
            print(f"           was {a}")
            print(f"           now {b}")
    before, after = source.split("\n"), back.split("\n")
    for extra in before[len(after):]:
        print(f"           lost {extra}")
    for extra in after[len(before):]:
        print(f"           gained {extra}")
