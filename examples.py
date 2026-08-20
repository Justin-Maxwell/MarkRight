"""Run the worked examples through the transpiler and print what comes out."""

from markright import (
    CR, EM, EN, MARK_BLANK, MARKER_OF_KIND, RAIL_CONTENT, RAIL_OTHER, SOH, US,
    VERSION,
)
from to_markdown import transpile


def build(lines: list[tuple[int, str, str]]) -> str:
    """Source from (depth, kind, text) triples.

    Kind "blank" is how these tables spell a ┅ line — a content node whose text
    is empty on purpose. It carries no text, and the line stops at the marker.
    """
    head = SOH + "MarkRight" + US + US.join([VERSION, "boxdraw", ""]) + CR
    body = [
        RAIL_CONTENT * depth + EM + MARK_BLANK if kind == "blank"
        else (RAIL_CONTENT if kind == "node" else RAIL_OTHER) * depth
        + EM + MARKER_OF_KIND[kind] + EN + text
        for depth, kind, text in lines
    ]
    return "\n".join([head] + body)


RELEASE_NOTES = [
    (1, "node", "Release notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "The ⸢breaking⸣ change"),
    (3, "metanode", "⸋ $heading"),
    (3, "node", "Config keys moved under ⸦server⸧."),
    (3, "node", "Old keys still work in ⹙0.9⹚, and warn."),
    (3, "node", "See ⸉the upgrade guide⸈¹⸊ before deploying."),
    (4, "metanode", "⸈¹ https://example.com/upgrade"),
]

HIERARCHY = [
    (1, "node", "Release notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "Config keys moved under ⸦server⸧."),
    (3, "node", "Old keys still work in ⹙0.9⹚, and warn."),
]

# The keyword scopes to the subtree: it bullets children that would otherwise
# have been paragraphs. Without it, Flour, Water and Salt are prose. Three
# leaves rather than two, so a keyword reaching only the first or only the last
# would be visible in the output.
KEYWORD_SCOPE = [
    (1, "node", "Notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "Ingredients"),
    (3, "metanode", "⸋ $heading"),
    (3, "metanode", "⸋ $unordered-list"),
    (3, "node", "Flour"),
    (3, "node", "Water"),
    (3, "node", "Salt"),
]

# Same shape, no keyword — the leaves stay prose.
KEYWORD_ABSENT = [
    (1, "node", "Notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "Ingredients"),
    (3, "metanode", "⸋ $heading"),
    (3, "node", "Flour"),
    (3, "node", "Water"),
    (3, "node", "Salt"),
]

# Structural bullets, no keyword anywhere: the child forces the level.
STRUCTURAL = [
    (1, "node", "Notes"),
    (2, "metanode", "⸋ $heading"),
    (2, "node", "Config moved"),
    (3, "node", "Old keys warn"),
    (2, "node", "A plain statement"),
    (2, "node", "A third sibling, also plain"),
]

# Crossing spans are valid data; GFM has to nest them.
CROSSING = [
    (1, "node", "Risk is ⸢contained to ⹙the EU⸣ tier only⹚."),
]

CASES = [
    ("Release notes", RELEASE_NOTES),
    ("Hierarchy needs a list", HIERARCHY),
    ("Keyword scopes to the subtree", KEYWORD_SCOPE),
    ("Same shape, keyword absent", KEYWORD_ABSENT),
    ("Structural bullets only", STRUCTURAL),
    ("Crossing spans", CROSSING),
]

if __name__ == "__main__":
    for title, lines in CASES:
        markdown, warnings = transpile(build(lines))
        print(f"=== {title} " + "=" * (54 - len(title)))
        print(markdown)
        if warnings:
            print("--- warnings: " + "; ".join(warnings))
        print()
