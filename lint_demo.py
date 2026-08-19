"""Feed the linter a deliberately broken document, one defect per line."""

from markright import CR, EM, EN, SOH, US
from lint import lint

BROKEN = "\n".join([
    SOH + "MarkRight" + US + "0.1" + US + "boxdraw" + US + CR,
    "┋" + EM + "━" + EN + "Root node",
    "┊" + EM + "┄" + EN + "Metadata with nothing to annotate",
    "┋┋" + EM + "━" + EN + "Child with a ⸢broken bracket",
    "┋┋┋┋" + EM + "━" + EN + "Jumped two levels",
    "┊┊┊┊┊" + EM + "┄" + EN + "⸋ $nonsense",
    "┋┊" + EM + "━" + EN + "Rails disagree with each other",
    "┊┊" + EM + "━" + EN + "Light rail carrying the node marker",
    "┋┋" + EM + "Marker missing entirely",
    "┋┋" + EM + "━" + EN + "See ⸉the guide⸈¹⸊",
    "┊┊┊" + EM + "┄" + EN + "⸈² https://example.com/never-used",
    "┋ ━ Plain spaces instead of EM and EN",
    "┋┋" + EM + "━" + EN,
])

if __name__ == "__main__":
    results = lint(BROKEN)
    for finding in results:
        print(finding)
    print(f"\n{len(results)} finding(s)")
